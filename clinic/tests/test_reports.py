import datetime
from decimal import Decimal

import pytest

from clinic import reports
from clinic.models import Appointment
from clinic.scheduling import KATHMANDU
from clinic.tests.factories import (
    AppointmentFactory,
    DepartmentFactory,
    DoctorFactory,
    PatientFactory,
    WeeklyScheduleFactory,
)

pytestmark = pytest.mark.django_db

S = Appointment.Status


def ktm(year, month, day, hour=9, minute=0):
    return datetime.datetime(year, month, day, hour, minute, tzinfo=KATHMANDU)


def appt(start, minutes=30, **kwargs):
    """An appointment that starts at ``start`` and lasts ``minutes``."""
    return AppointmentFactory(
        starts_at=start, ends_at=start + datetime.timedelta(minutes=minutes), **kwargs
    )


def schedule(doctor, weekday, start_hour, end_hour):
    return WeeklyScheduleFactory(
        doctor=doctor,
        weekday=weekday,
        start_time=datetime.time(start_hour, 0),
        end_time=datetime.time(end_hour, 0),
        slot_minutes=30,
    )


# ---------------------------------------------------------------- doctor_utilisation

MONDAY = datetime.date(2027, 1, 4)


def test_utilisation_counts_minutes_by_hand(django_assert_num_queries):
    doctor = DoctorFactory()
    schedule(doctor, 0, 9, 12)  # Monday 180 minutes
    schedule(doctor, 1, 9, 11)  # Tuesday 120 minutes  -> 300 scheduled
    appt(ktm(2027, 1, 4, 9, 0), 30, doctor=doctor)  # in the week, 30 minutes
    appt(ktm(2027, 1, 5, 9, 0), 30, doctor=doctor, status=S.COMPLETED)  # 30 minutes
    appt(ktm(2027, 1, 5, 10, 0), 30, doctor=doctor, status=S.CANCELLED)  # not active
    appt(ktm(2027, 1, 11, 9, 0), 30, doctor=doctor)  # next week
    appt(ktm(2027, 1, 3, 9, 0), 30, doctor=doctor)  # the week before

    with django_assert_num_queries(1):
        rows = list(reports.doctor_utilisation(MONDAY))

    assert len(rows) == 1
    assert rows[0].scheduled_minutes == 300
    assert rows[0].booked_minutes == 60
    assert rows[0].utilisation_percent == Decimal("20.0")


def test_utilisation_is_none_for_a_doctor_without_schedule():
    doctor = DoctorFactory()
    appt(ktm(2027, 1, 4, 9, 0), 30, doctor=doctor)

    row = reports.doctor_utilisation(MONDAY).get()

    assert row.scheduled_minutes == 0
    assert row.booked_minutes == 30
    assert row.utilisation_percent is None


def test_utilisation_of_a_doctor_with_no_appointments_is_zero():
    doctor = DoctorFactory()
    schedule(doctor, 0, 9, 10)

    row = reports.doctor_utilisation(MONDAY).get()

    assert row.booked_minutes == 0
    assert row.utilisation_percent == Decimal("0.0")


def test_utilisation_skips_inactive_doctors():
    DoctorFactory(is_active=False)
    active = DoctorFactory()

    assert [d.pk for d in reports.doctor_utilisation(MONDAY)] == [active.pk]


def test_joining_schedules_and_appointments_does_not_multiply_totals():
    """3 schedule blocks and 4 appointments: a plain join would give 12 rows and 12x totals."""
    doctor = DoctorFactory()
    schedule(doctor, 0, 9, 10)
    schedule(doctor, 1, 9, 10)
    schedule(doctor, 2, 9, 10)  # 180 scheduled
    for hour in (9, 10, 11, 12):
        appt(ktm(2027, 1, 4, hour, 0), 30, doctor=doctor)  # 120 booked

    row = reports.doctor_utilisation(MONDAY).get()

    assert row.scheduled_minutes == 180
    assert row.booked_minutes == 120
    assert row.utilisation_percent == Decimal("66.7")


def test_utilisation_query_count_does_not_grow_with_doctors(django_assert_num_queries):
    for _ in range(5):
        doctor = DoctorFactory()
        schedule(doctor, 0, 9, 12)
        appt(ktm(2027, 1, 4, 9, 0), 30, doctor=doctor)

    with django_assert_num_queries(1):
        assert len(list(reports.doctor_utilisation(MONDAY))) == 5


# ------------------------------------------------- patients_with_next_appointment

NOW = ktm(2027, 1, 4, 12, 0)


def test_next_appointment_picks_the_nearest_active_future_one(django_assert_num_queries):
    doctor = DoctorFactory(user__full_name="Asha Rai")
    other = DoctorFactory(user__full_name="Bikash Shah")
    patient = PatientFactory()
    appt(ktm(2027, 1, 4, 9, 0), doctor=doctor, patient=patient)  # past
    appt(ktm(2027, 1, 5, 9, 0), doctor=doctor, patient=patient, status=S.CANCELLED)  # cancelled
    appt(ktm(2027, 1, 8, 9, 0), doctor=doctor, patient=patient)  # later
    appt(ktm(2027, 1, 6, 9, 0), doctor=other, patient=patient)  # the next one

    with django_assert_num_queries(1):
        rows = list(reports.patients_with_next_appointment(NOW))

    assert len(rows) == 1
    assert rows[0].next_start == ktm(2027, 1, 6, 9, 0)
    assert rows[0].next_doctor_name == "Bikash Shah"


def test_patient_without_future_appointment_has_none():
    past_only = PatientFactory()
    appt(ktm(2027, 1, 4, 9, 0), patient=past_only)
    never = PatientFactory()

    rows = {p.pk: p for p in reports.patients_with_next_appointment(NOW)}

    assert len(rows) == 2
    for patient in (past_only, never):
        assert rows[patient.pk].next_start is None
        assert rows[patient.pk].next_doctor_name is None


def test_next_appointment_query_count_does_not_grow_with_patients(django_assert_num_queries):
    doctor = DoctorFactory()
    for i in range(6):
        appt(ktm(2027, 1, 5 + i, 9, 0), doctor=doctor)

    with django_assert_num_queries(1):
        assert len(list(reports.patients_with_next_appointment(NOW))) == 6


# ------------------------------------------------- no_show_rate_by_department


def department_doctor(name):
    return DoctorFactory(department=DepartmentFactory(name=name, slug=name.lower()))


def test_no_show_rate_is_counted_by_hand(django_assert_num_queries):
    general = department_doctor("General")
    skin = department_doctor("Skin")
    DepartmentFactory(name="Empty", slug="empty")

    # General in January: 2 completed, 1 no-show, 1 booked, 1 cancelled -> 4 active, 1 no-show.
    for day, status in [(5, S.COMPLETED), (6, S.COMPLETED), (7, S.NO_SHOW), (8, S.BOOKED)]:
        appt(ktm(2027, 1, day, 9, 0), doctor=general, status=status)
    appt(ktm(2027, 1, 9, 9, 0), doctor=general, status=S.CANCELLED)
    appt(ktm(2027, 2, 2, 9, 0), doctor=general, status=S.NO_SHOW)  # another month

    # Skin in January: 3 active, 1 no-show -> 33.3 %.
    for day, status in [(5, S.COMPLETED), (6, S.NO_SHOW), (7, S.COMPLETED)]:
        appt(ktm(2027, 1, day, 9, 0), doctor=skin, status=status)

    with django_assert_num_queries(1):
        rows = {d.name: d for d in reports.no_show_rate_by_department(2027, 1)}

    assert (rows["General"].appointments, rows["General"].no_shows) == (4, 1)
    assert rows["General"].no_show_rate == Decimal("25.0")
    assert (rows["Skin"].appointments, rows["Skin"].no_shows) == (3, 1)
    assert rows["Skin"].no_show_rate == Decimal("33.3")
    assert (rows["Empty"].appointments, rows["Empty"].no_shows) == (0, 0)
    assert rows["Empty"].no_show_rate is None


def test_no_show_month_follows_kathmandu_time():
    doctor = department_doctor("General")
    # 00:30 on 1 Feb in Kathmandu is 18:45 on 31 Jan in UTC: it belongs to February.
    appt(ktm(2027, 2, 1, 0, 30), doctor=doctor, status=S.NO_SHOW)
    # 23:30 on 31 Jan in Kathmandu is still January.
    appt(ktm(2027, 1, 31, 23, 30), doctor=doctor, status=S.NO_SHOW)

    january = reports.no_show_rate_by_department(2027, 1).get()
    february = reports.no_show_rate_by_department(2027, 2).get()

    assert january.appointments == 1
    assert february.appointments == 1


def test_no_show_december_looks_at_the_next_year_correctly():
    doctor = department_doctor("General")
    appt(ktm(2026, 12, 31, 23, 30), doctor=doctor, status=S.NO_SHOW)
    appt(ktm(2027, 1, 1, 0, 30), doctor=doctor, status=S.NO_SHOW)

    assert reports.no_show_rate_by_department(2026, 12).get().appointments == 1


# ------------------------------------------------------------ revenue_by_month


def test_revenue_sums_fee_at_booking_of_completed_only(django_assert_num_queries):
    skin = department_doctor("Skin")
    general = department_doctor("General")
    skin.consultation_fee = Decimal("500.00")
    skin.save()
    appt(ktm(2027, 1, 5, 9, 0), doctor=skin, status=S.COMPLETED)  # 500
    appt(ktm(2027, 1, 6, 9, 0), doctor=skin, status=S.COMPLETED)  # 500
    appt(ktm(2027, 1, 7, 9, 0), doctor=skin, status=S.NO_SHOW)  # not counted
    appt(ktm(2027, 1, 8, 9, 0), doctor=skin, status=S.BOOKED)  # not counted
    # The fee changes later: old appointments keep the old fee, so the revenue does not move.
    skin.consultation_fee = Decimal("900.00")
    skin.save()
    appt(ktm(2027, 2, 2, 9, 0), doctor=skin, status=S.COMPLETED)  # 900 in February
    appt(ktm(2027, 1, 5, 9, 0), doctor=general, status=S.COMPLETED)  # 500 General
    appt(ktm(2026, 12, 30, 9, 0), doctor=general, status=S.COMPLETED)  # another year

    with django_assert_num_queries(1):
        rows = list(reports.revenue_by_month(2027))

    assert [(r["department"], r["month"].month, r["revenue"]) for r in rows] == [
        ("General", 1, Decimal("500.00")),
        ("Skin", 1, Decimal("1000.00")),
        ("Skin", 2, Decimal("900.00")),
    ]


def test_revenue_month_follows_kathmandu_time():
    doctor = department_doctor("General")
    # 00:30 on 1 March in Kathmandu is 18:45 on 28 February in UTC: it is March revenue.
    appt(ktm(2027, 3, 1, 0, 30), doctor=doctor, status=S.COMPLETED)

    (row,) = reports.revenue_by_month(2027)

    assert row["month"] == ktm(2027, 3, 1, 0, 0)
    assert row["revenue"] == Decimal("500.00")


def test_revenue_year_follows_kathmandu_time():
    doctor = department_doctor("General")
    # 00:30 on 1 Jan 2027 in Kathmandu is still 2026 in UTC, but it is 2027 revenue.
    appt(ktm(2027, 1, 1, 0, 30), doctor=doctor, status=S.COMPLETED)

    assert len(reports.revenue_by_month(2026)) == 0
    assert len(reports.revenue_by_month(2027)) == 1


# ------------------------------------------------------ repeat_no_show_patients

TODAY = ktm(2027, 7, 1, 12, 0)


def no_shows(patient, *dates):
    for index, (month, day) in enumerate(dates):
        appt(ktm(2027, month, day, 9 + index, 0), patient=patient, status=S.NO_SHOW)


def test_repeat_no_show_patients_by_hand(django_assert_num_queries):
    three = PatientFactory()
    no_shows(three, (3, 1), (4, 2), (6, 20))
    appt(ktm(2027, 5, 10, 9, 0), patient=three, status=S.COMPLETED)  # last visit
    appt(ktm(2027, 2, 10, 9, 0), patient=three, status=S.COMPLETED)  # an older visit

    four_never_came = PatientFactory()
    no_shows(four_never_came, (2, 1), (3, 3), (4, 4), (5, 5))

    two = PatientFactory()
    no_shows(two, (3, 1), (4, 2))

    old_one = PatientFactory()  # 3 no-shows, but one is older than 6 months
    no_shows(old_one, (1, 1), (4, 2), (5, 3))

    with django_assert_num_queries(1):
        rows = list(reports.repeat_no_show_patients(now=TODAY))

    assert [(r.pk, r.no_shows) for r in rows] == [(four_never_came.pk, 4), (three.pk, 3)]
    assert rows[0].last_visit is None
    assert rows[1].last_visit == datetime.date(2027, 5, 10)


def test_repeat_no_show_options_change_the_result():
    patient = PatientFactory()
    no_shows(patient, (5, 1), (6, 2))

    assert list(reports.repeat_no_show_patients(now=TODAY)) == []
    assert list(reports.repeat_no_show_patients(min_count=2, now=TODAY)) == [patient]
    assert list(reports.repeat_no_show_patients(min_count=2, months=1, now=TODAY)) == []


def test_last_visit_date_follows_kathmandu_time():
    patient = PatientFactory()
    no_shows(patient, (5, 1), (5, 2), (5, 3))
    # 00:30 on 10 June in Kathmandu is still 9 June in UTC.
    appt(ktm(2027, 6, 10, 0, 30), patient=patient, status=S.COMPLETED)

    (row,) = reports.repeat_no_show_patients(now=TODAY)

    assert row.last_visit == datetime.date(2027, 6, 10)


def test_months_before_handles_short_months_and_year_change():
    assert reports.months_before(ktm(2027, 3, 31, 12, 0), 1) == ktm(2027, 2, 28, 12, 0)
    assert reports.months_before(ktm(2027, 2, 10, 12, 0), 6) == ktm(2026, 8, 10, 12, 0)
