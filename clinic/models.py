import datetime

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import connection, models
from django.db.models.functions import Lower
from django.utils import timezone

from clinic.validators import normalise_phone


class Department(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="clinic_department_name_ci_unique"),
        ]

    def __str__(self):
        return self.name


class Doctor(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="doctor_profile",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="doctors",
    )
    nmc_number = models.CharField(
        "NMC registration number",
        max_length=10,
        unique=True,
        validators=[RegexValidator(r"^[0-9]+\Z", "Use digits only.")],
    )
    consultation_fee = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(10000)],
    )
    bio = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(consultation_fee__gte=0) & models.Q(consultation_fee__lte=10000),
                name="clinic_doctor_fee_between_0_and_10000",
            ),
        ]

    def __str__(self):
        return f"Dr. {self.user.full_name or self.user.email}"


class Patient(models.Model):
    class Sex(models.TextChoices):
        FEMALE = "F", "Female"
        MALE = "M", "Male"
        OTHER = "O", "Other"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="patient_profile",
    )
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    date_of_birth = models.DateField()
    sex = models.CharField(max_length=1, choices=Sex.choices)
    record_number = models.PositiveIntegerField(unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                Lower("full_name"),
                "phone",
                "date_of_birth",
                name="clinic_patient_identity_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(phone__regex=r"^9[78][0-9]{8}$"),
                name="clinic_patient_phone_10_digits_97_or_98",
            ),
        ]

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        if self.record_number is None:
            self.record_number = next_record_number()
        super().save(*args, **kwargs)

    @property
    def record_label(self):
        """The record number as people see it, for example CD-000123."""
        if self.record_number is None:
            return ""
        return f"CD-{self.record_number:06d}"

    def clean(self):
        super().clean()
        errors = {}

        if self.phone:
            try:
                self.phone = normalise_phone(self.phone)
            except ValidationError as exc:
                errors["phone"] = exc

        if self.date_of_birth:
            today = timezone.localdate()
            try:
                oldest = today.replace(year=today.year - 120)
            except ValueError:  # 29 February
                oldest = today.replace(year=today.year - 120, day=28)
            if self.date_of_birth > today:
                errors["date_of_birth"] = "Date of birth cannot be in the future."
            elif self.date_of_birth < oldest:
                errors["date_of_birth"] = "Date of birth cannot be more than 120 years ago."

        if errors:
            raise ValidationError(errors)


def minutes_of(value):
    """Minutes since midnight for a time of day."""
    return value.hour * 60 + value.minute


class WeeklySchedule(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    SLOT_LENGTHS = (10, 15, 20, 30)

    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.PROTECT,
        related_name="weekly_schedules",
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(
        choices=[(minutes, f"{minutes} minutes") for minutes in SLOT_LENGTHS],
        default=15,
    )

    class Meta:
        ordering = ["doctor", "weekday", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="clinic_schedule_end_after_start",
            ),
            models.CheckConstraint(
                condition=models.Q(slot_minutes__in=[10, 15, 20, 30]),
                name="clinic_schedule_slot_length_allowed",
            ),
            models.CheckConstraint(
                condition=models.Q(start_time__gte=datetime.time(6, 0))
                & models.Q(end_time__lte=datetime.time(21, 0)),
                name="clinic_schedule_hours_06_to_21",
            ),
        ]

    def __str__(self):
        return (
            f"{self.doctor} {self.get_weekday_display()} "
            f"{self.start_time:%H:%M}-{self.end_time:%H:%M}"
        )

    def clean(self):
        super().clean()
        if self.start_time is None or self.end_time is None:
            return

        errors = {}
        start = minutes_of(self.start_time)
        end = minutes_of(self.end_time)

        if end <= start:
            errors["end_time"] = "End time must be after start time."
        elif self.slot_minutes and (end - start) % self.slot_minutes != 0:
            errors["slot_minutes"] = "The block length must be a whole number of slots."

        if not errors and self.doctor_id and self.weekday is not None:
            overlapping = WeeklySchedule.objects.filter(
                doctor_id=self.doctor_id,
                weekday=self.weekday,
                start_time__lt=self.end_time,
                end_time__gt=self.start_time,
            ).exclude(pk=self.pk)
            if overlapping.exists():
                errors["start_time"] = (
                    "This block overlaps another block of the same doctor on the same weekday."
                )

        if errors:
            raise ValidationError(errors)


class TimeOff(models.Model):
    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.PROTECT,
        related_name="time_off",
    )
    first_date = models.DateField()
    last_date = models.DateField()
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["first_date"]
        verbose_name_plural = "time off"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(last_date__gte=models.F("first_date")),
                name="clinic_timeoff_last_not_before_first",
            ),
        ]

    def __str__(self):
        return f"{self.doctor} {self.first_date} to {self.last_date}"

    def clean(self):
        super().clean()
        if self.first_date and self.last_date and self.last_date < self.first_date:
            raise ValidationError({"last_date": "Last date cannot be before the first date."})


class TsTzRange(models.Func):
    """TSTZRANGE(start, end, '[)'): the start is inside the range, the end is outside."""

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class AppointmentQuerySet(models.QuerySet):
    def active(self):
        """Appointments that still take up time: everything except cancelled."""
        return self.exclude(status=Appointment.Status.CANCELLED)

    def upcoming(self, now):
        return self.active().filter(starts_at__gte=now).order_by("starts_at")

    def overlapping(self, start, end):
        """Appointments that overlap [start, end). Touching ones do not count."""
        return self.filter(starts_at__lt=end, ends_at__gt=start)

    def for_local_day(self, local_date):
        """Appointments that start on one calendar day in Kathmandu time."""
        zone = timezone.get_default_timezone()
        day_start = datetime.datetime.combine(local_date, datetime.time.min, tzinfo=zone)
        next_day = datetime.datetime.combine(
            local_date + datetime.timedelta(days=1), datetime.time.min, tzinfo=zone
        )
        return self.filter(starts_at__gte=day_start, starts_at__lt=next_day)


class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        CONFIRMED = "confirmed", "Confirmed"
        CHECKED_IN = "checked_in", "Checked in"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No show"

    patient = models.ForeignKey(
        Patient,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.BOOKED)
    reason = models.CharField(max_length=300, blank=True)
    fee_at_booking = models.DecimalField(max_digits=7, decimal_places=2, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="appointments_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AppointmentQuerySet.as_manager()

    class Meta:
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["doctor", "starts_at"], name="clinic_appt_doctor_start_idx"),
            models.Index(fields=["patient", "starts_at"], name="clinic_appt_patient_start_idx"),
            # For "next appointment of every patient" (Day 12): only active rows, and the doctor
            # is stored inside the index, so PostgreSQL can answer from the index alone.
            models.Index(
                fields=["patient", "starts_at"],
                include=["doctor"],
                condition=~models.Q(status="cancelled"),
                name="clinic_appt_patient_next_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="clinic_appt_end_after_start",
            ),
            ExclusionConstraint(
                name="clinic_appt_no_doctor_overlap",
                expressions=[
                    (TsTzRange("starts_at", "ends_at", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("doctor", RangeOperators.EQUAL),
                ],
                condition=~models.Q(status="cancelled"),
            ),
            ExclusionConstraint(
                name="clinic_appt_no_patient_overlap",
                expressions=[
                    (TsTzRange("starts_at", "ends_at", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("patient", RangeOperators.EQUAL),
                ],
                condition=~models.Q(status="cancelled"),
            ),
        ]

    def __str__(self):
        return f"{self.patient} with {self.doctor} at {self.starts_at:%Y-%m-%d %H:%M}"

    def save(self, *args, **kwargs):
        if self.fee_at_booking is None:
            self.fee_at_booking = self.doctor.consultation_fee
        super().save(*args, **kwargs)


def next_record_number():
    """Take the next patient record number from the PostgreSQL sequence."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('clinic_patient_record_seq')")
        return cursor.fetchone()[0]
