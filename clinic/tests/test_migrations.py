import datetime
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from clinic.tests.factories import PatientFactory

BEFORE = [("clinic", "0003_appointments")]
AFTER = [("clinic", "0006_record_number_unique_fee_required")]


def migrate(targets):
    """Move the test database to these migrations and return the historical models."""
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return MigrationExecutor(connection).loader.project_state(targets).apps


@pytest.fixture
def restore_latest_migrations():
    yield
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db(transaction=True)
def test_old_rows_are_filled_forward_and_the_move_can_be_reversed(restore_latest_migrations):
    old = migrate(BEFORE)
    User = old.get_model("accounts", "User")
    Department = old.get_model("clinic", "Department")
    Doctor = old.get_model("clinic", "Doctor")
    Patient = old.get_model("clinic", "Patient")
    Appointment = old.get_model("clinic", "Appointment")

    department = Department.objects.create(name="General", slug="general")
    cheap = Doctor.objects.create(
        user=User.objects.create(email="d1@example.com"),
        department=department,
        nmc_number="1001",
        consultation_fee=Decimal("400.00"),
    )
    dear = Doctor.objects.create(
        user=User.objects.create(email="d2@example.com"),
        department=department,
        nmc_number="1002",
        consultation_fee=Decimal("700.00"),
    )
    staff = User.objects.create(email="staff@example.com")

    def make_patient(name, phone, created):
        patient = Patient.objects.create(
            full_name=name, phone=phone, date_of_birth=datetime.date(1990, 1, 1), sex="F"
        )
        Patient.objects.filter(pk=patient.pk).update(created_at=created)
        return patient

    early = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    late = datetime.datetime(2026, 2, 1, tzinfo=datetime.UTC)
    make_patient("Newest", "9700000001", late)
    older_a = make_patient("Older A", "9700000002", early)
    newest = Patient.objects.get(full_name="Newest")
    make_patient("Older B", "9700000003", early)

    start = datetime.datetime(2027, 1, 4, 9, 0, tzinfo=datetime.UTC)
    end = start + datetime.timedelta(minutes=15)
    one = Appointment.objects.create(
        patient=newest, doctor=cheap, starts_at=start, ends_at=end, created_by=staff
    )
    two = Appointment.objects.create(
        patient=older_a, doctor=dear, starts_at=start, ends_at=end, created_by=staff
    )

    new = migrate(AFTER)
    numbers = {
        p.full_name: p.record_number for p in new.get_model("clinic", "Patient").objects.all()
    }
    assert numbers == {"Older A": 1, "Older B": 2, "Newest": 3}
    fees = {a.pk: a.fee_at_booking for a in new.get_model("clinic", "Appointment").objects.all()}
    assert fees == {one.pk: Decimal("400.00"), two.pk: Decimal("700.00")}

    # The sequence carries on after the filled rows.
    assert PatientFactory(phone="9711111111").record_number == 4

    # Going back keeps the rows, and going forward again gives the same numbers.
    back = migrate(BEFORE)
    assert back.get_model("clinic", "Patient").objects.count() == 4
    again = migrate(AFTER)
    again_numbers = {
        p.full_name: p.record_number for p in again.get_model("clinic", "Patient").objects.all()
    }
    assert {name: again_numbers[name] for name in numbers} == numbers
    assert sorted(again_numbers.values()) == [1, 2, 3, 4]
