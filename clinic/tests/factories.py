import datetime
from decimal import Decimal

import factory

from accounts.tests.factories import UserFactory
from clinic.models import Appointment, Department, Doctor, Patient, TimeOff, WeeklySchedule
from clinic.scheduling import KATHMANDU


class DepartmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Department

    name = factory.Sequence(lambda n: f"Department {n}")
    slug = factory.Sequence(lambda n: f"department-{n}")


class DoctorFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Doctor

    user = factory.SubFactory(UserFactory)
    department = factory.SubFactory(DepartmentFactory)
    nmc_number = factory.Sequence(lambda n: str(10000 + n))
    consultation_fee = Decimal("500.00")
    bio = "General practitioner."


class PatientFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Patient

    full_name = factory.Sequence(lambda n: f"Patient {n}")
    phone = factory.Sequence(lambda n: f"98{n:08d}")
    date_of_birth = datetime.date(1990, 1, 15)
    sex = Patient.Sex.FEMALE


class WeeklyScheduleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WeeklySchedule

    doctor = factory.SubFactory(DoctorFactory)
    weekday = WeeklySchedule.Weekday.MONDAY
    start_time = datetime.time(9, 0)
    end_time = datetime.time(12, 0)
    slot_minutes = 30


class TimeOffFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TimeOff

    doctor = factory.SubFactory(DoctorFactory)
    first_date = datetime.date(2027, 1, 4)
    last_date = datetime.date(2027, 1, 6)
    reason = "Holiday"


class AppointmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Appointment

    patient = factory.SubFactory(PatientFactory)
    doctor = factory.SubFactory(DoctorFactory)
    created_by = factory.SubFactory(UserFactory)
    starts_at = datetime.datetime(2027, 1, 4, 9, 0, tzinfo=KATHMANDU)
    ends_at = factory.LazyAttribute(lambda o: o.starts_at + datetime.timedelta(minutes=15))
    reason = "Check-up"
