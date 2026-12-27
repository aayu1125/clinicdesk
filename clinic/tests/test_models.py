import datetime
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from accounts.tests.factories import UserFactory
from clinic.tests.factories import DepartmentFactory, DoctorFactory, PatientFactory

pytestmark = pytest.mark.django_db


def test_department_name_is_unique_ignoring_case_in_database():
    DepartmentFactory(name="Cardiology")
    with pytest.raises(IntegrityError), transaction.atomic():
        DepartmentFactory(name="CARDIOLOGY")


def test_department_name_is_unique_ignoring_case_in_full_clean():
    DepartmentFactory(name="Cardiology")
    duplicate = DepartmentFactory.build(name="cardiology", slug="other-slug")
    with pytest.raises(ValidationError):
        duplicate.full_clean()


@pytest.mark.parametrize("fee", ["-0.01", "10000.01", "-500"])
def test_doctor_fee_outside_range_is_refused_by_database(fee):
    with pytest.raises(IntegrityError), transaction.atomic():
        DoctorFactory(consultation_fee=Decimal(fee))


@pytest.mark.parametrize("fee", ["0", "10000"])
def test_doctor_fee_limits_are_allowed(fee):
    doctor = DoctorFactory(consultation_fee=Decimal(fee))
    doctor.full_clean()


def test_doctor_fee_out_of_range_fails_full_clean():
    doctor = DoctorFactory()
    doctor.consultation_fee = Decimal("10001")
    with pytest.raises(ValidationError):
        doctor.full_clean()


def test_doctor_nmc_number_is_unique():
    DoctorFactory(nmc_number="12345")
    with pytest.raises(IntegrityError), transaction.atomic():
        DoctorFactory(nmc_number="12345")


@pytest.mark.parametrize("number", ["12ab", "12 34", "123\n", "-123"])
def test_doctor_nmc_number_must_be_digits(number):
    doctor = DoctorFactory()
    doctor.nmc_number = number
    with pytest.raises(ValidationError) as error:
        doctor.full_clean()
    assert "nmc_number" in error.value.message_dict


def test_department_with_doctors_cannot_be_deleted():
    doctor = DoctorFactory()
    with pytest.raises(ProtectedError):
        doctor.department.delete()


def test_user_with_doctor_profile_cannot_be_deleted():
    doctor = DoctorFactory()
    with pytest.raises(ProtectedError):
        doctor.user.delete()


def test_patient_identity_is_unique_ignoring_name_case():
    PatientFactory(full_name="Sita Rai", phone="9841234567")
    with pytest.raises(IntegrityError), transaction.atomic():
        PatientFactory(full_name="SITA RAI", phone="9841234567")


def test_same_name_with_different_phone_is_allowed():
    PatientFactory(full_name="Sita Rai", phone="9841234567")
    PatientFactory(full_name="Sita Rai", phone="9841234568")


@pytest.mark.parametrize("phone", ["1234567890", "9641234567", "98412345", "+977 984-1234567"])
def test_patient_phone_must_be_ten_digits_in_database(phone):
    with pytest.raises(IntegrityError), transaction.atomic():
        PatientFactory(phone=phone)


def test_patient_full_clean_normalises_phone():
    patient = PatientFactory.build(phone="+977 984-1234567")
    patient.full_clean()
    assert patient.phone == "9841234567"


def test_patient_full_clean_refuses_bad_phone():
    patient = PatientFactory.build(phone="12345")
    with pytest.raises(ValidationError) as error:
        patient.full_clean()
    assert "phone" in error.value.message_dict


def test_patient_birth_date_in_future_is_refused():
    tomorrow = timezone.localdate() + datetime.timedelta(days=1)
    patient = PatientFactory.build(date_of_birth=tomorrow)
    with pytest.raises(ValidationError) as error:
        patient.full_clean()
    assert "date_of_birth" in error.value.message_dict


def test_patient_birth_date_more_than_120_years_ago_is_refused():
    patient = PatientFactory.build(date_of_birth=datetime.date(1800, 1, 1))
    with pytest.raises(ValidationError) as error:
        patient.full_clean()
    assert "date_of_birth" in error.value.message_dict


def test_patient_without_login_is_allowed():
    patient = PatientFactory(user=None)
    patient.full_clean()


def test_deleting_user_keeps_the_patient_record():
    user = UserFactory()
    patient = PatientFactory(user=user)
    user.delete()
    patient.refresh_from_db()
    assert patient.user is None
