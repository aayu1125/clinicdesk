import datetime
import re
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from clinic.models import Appointment, Patient
from clinic.tests.factories import AppointmentFactory, DoctorFactory, PatientFactory

pytestmark = pytest.mark.django_db


def test_new_patients_get_different_increasing_numbers():
    first = PatientFactory()
    second = PatientFactory()
    assert second.record_number > first.record_number


def test_record_label_is_cd_and_six_digits():
    patient = PatientFactory()
    assert re.fullmatch(r"CD-[0-9]{6}", patient.record_label)
    assert patient.record_label == f"CD-{patient.record_number:06d}"


def test_an_unsaved_patient_has_no_label():
    assert PatientFactory.build().record_label == ""


def test_saving_again_keeps_the_same_number():
    patient = PatientFactory()
    number = patient.record_number
    patient.full_name = "Changed Name"
    patient.save()
    patient.refresh_from_db()
    assert patient.record_number == number


def test_record_number_is_unique_in_database():
    first = PatientFactory()
    second = PatientFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        Patient.objects.filter(pk=second.pk).update(record_number=first.record_number)


def test_new_appointment_copies_the_doctor_fee():
    doctor = DoctorFactory(consultation_fee=Decimal("500.00"))
    appointment = AppointmentFactory(doctor=doctor)
    assert appointment.fee_at_booking == Decimal("500.00")


def test_changing_the_doctor_fee_does_not_change_old_appointments():
    doctor = DoctorFactory(consultation_fee=Decimal("500.00"))
    old = AppointmentFactory(doctor=doctor)
    doctor.consultation_fee = Decimal("800.00")
    doctor.save()
    new = AppointmentFactory(doctor=doctor, starts_at=old.starts_at + datetime.timedelta(hours=1))
    old.refresh_from_db()
    assert old.fee_at_booking == Decimal("500.00")
    assert new.fee_at_booking == Decimal("800.00")


def test_fee_at_booking_is_required_in_database():
    appointment = AppointmentFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        Appointment.objects.filter(pk=appointment.pk).update(fee_at_booking=None)
