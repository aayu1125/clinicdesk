import datetime
from decimal import Decimal

import factory

from accounts.tests.factories import UserFactory
from clinic.models import Department, Doctor, Patient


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
