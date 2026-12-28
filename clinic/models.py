import datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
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
