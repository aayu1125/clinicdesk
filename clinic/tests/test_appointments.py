import datetime

import pytest
from django.db import IntegrityError, transaction

from clinic.models import Appointment
from clinic.scheduling import KATHMANDU
from clinic.tests.factories import AppointmentFactory, DoctorFactory

pytestmark = pytest.mark.django_db

NINE = datetime.datetime(2027, 1, 4, 9, 0, tzinfo=KATHMANDU)


def at(minutes):
    """A moment this many minutes after 09:00 on Monday 4 Jan 2027, Kathmandu time."""
    return NINE + datetime.timedelta(minutes=minutes)


@pytest.mark.parametrize(
    ("start", "end", "clashes"),
    [
        pytest.param(15, 45, True, id="starts-inside"),
        pytest.param(-15, 15, True, id="ends-inside"),
        pytest.param(5, 20, True, id="inside"),
        pytest.param(-10, 40, True, id="around"),
        pytest.param(0, 30, True, id="equal"),
        pytest.param(30, 60, False, id="touching-after"),
        pytest.param(-30, 0, False, id="touching-before"),
        pytest.param(60, 90, False, id="far-after"),
    ],
)
def test_same_doctor_cannot_be_double_booked(start, end, clashes):
    existing = AppointmentFactory(starts_at=at(0), ends_at=at(30))
    if clashes:
        with pytest.raises(IntegrityError) as error, transaction.atomic():
            AppointmentFactory(doctor=existing.doctor, starts_at=at(start), ends_at=at(end))
        assert "clinic_appt_no_doctor_overlap" in str(error.value)
    else:
        AppointmentFactory(doctor=existing.doctor, starts_at=at(start), ends_at=at(end))


def test_same_patient_cannot_be_with_two_doctors_at_once():
    existing = AppointmentFactory(starts_at=at(0), ends_at=at(30))
    other_doctor = DoctorFactory()
    with pytest.raises(IntegrityError) as error, transaction.atomic():
        AppointmentFactory(
            patient=existing.patient,
            doctor=other_doctor,
            starts_at=at(15),
            ends_at=at(45),
        )
    assert "clinic_appt_no_patient_overlap" in str(error.value)


def test_two_doctors_can_have_appointments_at_the_same_time():
    AppointmentFactory(starts_at=at(0), ends_at=at(30))
    AppointmentFactory(starts_at=at(0), ends_at=at(30))
    assert Appointment.objects.count() == 2


def test_cancelled_appointment_frees_the_time():
    first = AppointmentFactory(starts_at=at(0), ends_at=at(30))
    first.status = Appointment.Status.CANCELLED
    first.save()
    AppointmentFactory(doctor=first.doctor, patient=first.patient, starts_at=at(0), ends_at=at(30))


def test_a_cancelled_appointment_can_overlap_an_active_one():
    active = AppointmentFactory(starts_at=at(0), ends_at=at(30))
    AppointmentFactory(
        doctor=active.doctor,
        patient=active.patient,
        status=Appointment.Status.CANCELLED,
        starts_at=at(10),
        ends_at=at(20),
    )


@pytest.mark.parametrize(
    "status",
    [status for status in Appointment.Status if status != Appointment.Status.CANCELLED],
)
def test_every_status_except_cancelled_blocks_the_time(status):
    existing = AppointmentFactory(status=status, starts_at=at(0), ends_at=at(30))
    with pytest.raises(IntegrityError), transaction.atomic():
        AppointmentFactory(doctor=existing.doctor, starts_at=at(10), ends_at=at(20))


@pytest.mark.parametrize(
    ("start", "end"),
    [pytest.param(30, 0, id="end-before-start"), pytest.param(10, 10, id="end-equals-start")],
)
def test_end_must_be_after_start_in_database(start, end):
    with pytest.raises(IntegrityError) as error, transaction.atomic():
        AppointmentFactory(starts_at=at(start), ends_at=at(end))
    assert "clinic_appt_end_after_start" in str(error.value)


def test_active_leaves_out_cancelled_appointments():
    kept = AppointmentFactory()
    AppointmentFactory(status=Appointment.Status.CANCELLED)
    assert list(Appointment.objects.active()) == [kept]


def test_overlapping_uses_half_open_ranges():
    existing = AppointmentFactory(starts_at=at(0), ends_at=at(30))
    assert list(Appointment.objects.overlapping(at(29), at(60))) == [existing]
    assert list(Appointment.objects.overlapping(at(30), at(60))) == []
    assert list(Appointment.objects.overlapping(at(-30), at(0))) == []


def test_upcoming_is_sorted_and_skips_past_and_cancelled():
    AppointmentFactory(starts_at=at(-60))
    later = AppointmentFactory(starts_at=at(120))
    sooner = AppointmentFactory(starts_at=at(60))
    AppointmentFactory(starts_at=at(90), status=Appointment.Status.CANCELLED)
    assert list(Appointment.objects.upcoming(at(0))) == [sooner, later]


def test_for_local_day_uses_kathmandu_midnight():
    def kathmandu(day, hour, minute):
        return datetime.datetime(2027, 1, day, hour, minute, tzinfo=KATHMANDU)

    AppointmentFactory(starts_at=kathmandu(3, 23, 59))
    first = AppointmentFactory(starts_at=kathmandu(4, 0, 10))
    last = AppointmentFactory(starts_at=kathmandu(4, 23, 59))
    AppointmentFactory(starts_at=kathmandu(5, 0, 0))
    found = Appointment.objects.for_local_day(datetime.date(2027, 1, 4))
    assert list(found) == [first, last]
