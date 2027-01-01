"""Report functions: real clinic questions answered inside the database.

Rules for every function here
-----------------------------
* The totals are computed by PostgreSQL. No function loops over rows in Python to add things up.
* Each function runs a fixed number of queries (stated in its docstring), however many rows exist.
* "Active" appointments are all appointments except cancelled ones (same as
  ``Appointment.objects.active()``).
* Months and dates follow Kathmandu time, not UTC.
* Two different reverse relations are never annotated in one query, because that multiplies the
  rows and inflates the sums. Each sum that needs its own table uses its own ``Subquery``.
"""

import datetime

from django.db.models import (
    Count,
    DecimalField,
    F,
    Max,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Cast, Coalesce, Extract, NullIf, Round, TruncDate, TruncMonth
from django.utils import timezone

from clinic.models import Appointment, Department, Doctor, Patient, WeeklySchedule
from clinic.scheduling import KATHMANDU

ACTIVE = ~Q(status=Appointment.Status.CANCELLED)


def kathmandu_midnight(local_date):
    """The moment a Kathmandu calendar day starts, as an aware datetime."""
    return datetime.datetime.combine(local_date, datetime.time.min, tzinfo=KATHMANDU)


def month_range(year, month):
    """First moment of the month and first moment of the next month, in Kathmandu time."""
    first = datetime.date(year, month, 1)
    following = datetime.date(year + (month == 12), month % 12 + 1, 1)
    return kathmandu_midnight(first), kathmandu_midnight(following)


def months_before(moment, months):
    """The same moment this many calendar months earlier (the day is cut back if needed)."""
    local = moment.astimezone(KATHMANDU)
    index = local.year * 12 + (local.month - 1) - months
    year, month = divmod(index, 12)
    month += 1
    day = min(local.day, (month_range(year, month)[1] - month_range(year, month)[0]).days)
    return local.replace(year=year, month=month, day=day)


def minutes_between(start_field, end_field):
    """A database expression: the length of [start, end) in minutes."""
    return Extract(F(end_field) - F(start_field), "epoch") / 60


def percent(part, whole):
    """part / whole as a percentage with one decimal. It is NULL (None) when whole is 0 or NULL."""
    number = DecimalField(max_digits=12, decimal_places=2)
    ratio = Cast(part, number) * 100
    return Round(ratio / NullIf(Cast(whole, number), Value(0, output_field=number)), 1)


def doctor_utilisation(week_start):
    """Every active doctor with scheduled minutes, booked minutes and utilisation in one week.

    ``week_start`` is the first day of a 7 day week (a date, Kathmandu time).

    Each row (a Doctor) gets three extra values:
    * ``scheduled_minutes``: the length of all weekly schedule blocks of the doctor (0 if none).
    * ``booked_minutes``: minutes of active appointments that start inside the week (0 if none).
    * ``utilisation_percent``: booked / scheduled * 100 with one decimal, or ``None`` when the
      doctor has no schedule.

    Known limit: time off is ignored. A doctor on leave for the whole week still counts all
    scheduled minutes, so the percentage is too low for that week.

    It runs 1 query. Schedules and appointments are summed in separate subqueries, so joining
    them does not multiply the totals.
    """
    week_begin = kathmandu_midnight(week_start)
    week_end = kathmandu_midnight(week_start + datetime.timedelta(days=7))

    scheduled = (
        WeeklySchedule.objects.filter(doctor=OuterRef("pk"))
        .order_by()
        .values("doctor")
        .annotate(total=Sum(minutes_between("start_time", "end_time")))
        .values("total")
    )
    booked = (
        Appointment.objects.filter(ACTIVE, doctor=OuterRef("pk"))
        .filter(starts_at__gte=week_begin, starts_at__lt=week_end)
        .order_by()
        .values("doctor")
        .annotate(total=Sum(minutes_between("starts_at", "ends_at")))
        .values("total")
    )
    number = DecimalField(max_digits=12, decimal_places=2)
    return (
        Doctor.objects.filter(is_active=True)
        .annotate(
            scheduled_minutes=Coalesce(
                Subquery(scheduled, output_field=number), Value(0), output_field=number
            ),
            booked_minutes=Coalesce(
                Subquery(booked, output_field=number), Value(0), output_field=number
            ),
        )
        .annotate(utilisation_percent=percent(F("booked_minutes"), F("scheduled_minutes")))
        .order_by("pk")
    )


def patients_with_next_appointment(now=None):
    """Every patient with the start and the doctor's name of their next active appointment.

    "Next" means the earliest active appointment that starts at or after ``now``. A patient with
    none has ``None`` in both ``next_start`` and ``next_doctor_name``.

    It runs 1 query (two subqueries inside it, one per value).
    """
    now = now or timezone.now()
    upcoming = Appointment.objects.filter(
        ACTIVE, patient=OuterRef("pk"), starts_at__gte=now
    ).order_by("starts_at")
    return Patient.objects.annotate(
        next_start=Subquery(upcoming.values("starts_at")[:1]),
        next_doctor_name=Subquery(upcoming.values("doctor__user__full_name")[:1]),
    ).order_by("pk")


def no_show_rate_by_department(year, month):
    """Per department: active appointments, no-shows and the no-show rate in one month.

    The month is a Kathmandu calendar month. Cancelled appointments are left out of both the
    count and the rate (a cancelled slot is not a no-show). Every department is listed; one with
    no appointments has 0, 0 and a rate of ``None``.

    Each row (a Department) gets ``appointments``, ``no_shows`` and ``no_show_rate`` (percent,
    one decimal). It runs 1 query, using conditional aggregation.
    """
    first, following = month_range(year, month)
    in_month = Q(doctors__appointments__starts_at__gte=first) & Q(
        doctors__appointments__starts_at__lt=following
    )
    active = ~Q(doctors__appointments__status=Appointment.Status.CANCELLED)
    no_show = Q(doctors__appointments__status=Appointment.Status.NO_SHOW)
    return (
        Department.objects.annotate(
            appointments=Count("doctors__appointments", filter=in_month & active),
            no_shows=Count("doctors__appointments", filter=in_month & no_show),
        )
        .annotate(no_show_rate=percent(F("no_shows"), F("appointments")))
        .order_by("name")
    )


def revenue_by_month(year):
    """Per department and month: the sum of ``fee_at_booking`` of completed appointments.

    Returns a queryset of dicts with ``department`` (name), ``month`` (the first moment of the
    month, Kathmandu time) and ``revenue``. The year and the months follow Kathmandu time, so an
    appointment at 00:30 on the 1st belongs to that month, not to the month before. A department
    and month with no completed appointment has no row. It runs 1 query.
    """
    year_begin = kathmandu_midnight(datetime.date(year, 1, 1))
    year_end = kathmandu_midnight(datetime.date(year + 1, 1, 1))
    return (
        Appointment.objects.filter(status=Appointment.Status.COMPLETED)
        .filter(starts_at__gte=year_begin, starts_at__lt=year_end)
        .annotate(department=F("doctor__department__name"))
        .annotate(month=TruncMonth("starts_at", tzinfo=KATHMANDU))
        .values("department", "month")
        .annotate(revenue=Sum("fee_at_booking"))
        .order_by("department", "month")
    )


def repeat_no_show_patients(min_count=3, months=6, now=None):
    """Patients with at least ``min_count`` no-shows in the last ``months`` months.

    Each row (a Patient) gets ``no_shows`` (how many in that time) and ``last_visit`` (the
    Kathmandu date of their latest completed appointment, or ``None`` if they never came).
    The most no-shows come first. It runs 1 query.
    """
    now = now or timezone.now()
    since = months_before(now, months)
    recent_no_show = Q(
        appointments__status=Appointment.Status.NO_SHOW,
        appointments__starts_at__gte=since,
        appointments__starts_at__lte=now,
    )
    completed = Q(appointments__status=Appointment.Status.COMPLETED)
    return (
        Patient.objects.annotate(
            no_shows=Count("appointments", filter=recent_no_show),
            last_visit=TruncDate(
                Max("appointments__starts_at", filter=completed), tzinfo=KATHMANDU
            ),
        )
        .filter(no_shows__gte=min_count)
        .order_by("-no_shows", "pk")
    )
