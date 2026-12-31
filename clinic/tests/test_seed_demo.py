import datetime
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from clinic.models import Appointment, Department, Doctor, Patient, TimeOff, WeeklySchedule
from clinic.scheduling import KATHMANDU

TODAY = datetime.date(2027, 1, 10)
SMALL = {"doctors": 3, "patients": 60, "days": 10, "seed": 7, "today": TODAY}


@pytest.fixture(autouse=True)
def debug_on(settings):
    """The test settings have DEBUG off; the command needs it on."""
    settings.DEBUG = True


def seed(**options):
    out = StringIO()
    call_command("seed_demo", stdout=out, **{**SMALL, **options})
    return out.getvalue()


def snapshot():
    """Everything the seed made, with no database ids, so two runs can be compared."""
    return {
        "patients": list(
            Patient.objects.order_by("record_number").values_list(
                "record_number", "full_name", "phone", "date_of_birth", "sex"
            )
        ),
        "appointments": list(
            Appointment.objects.order_by("starts_at", "doctor__nmc_number").values_list(
                "doctor__nmc_number",
                "patient__record_number",
                "starts_at",
                "ends_at",
                "status",
                "reason",
                "fee_at_booking",
            )
        ),
        "schedules": list(
            WeeklySchedule.objects.order_by(
                "doctor__nmc_number", "weekday", "start_time"
            ).values_list("doctor__nmc_number", "weekday", "start_time", "end_time", "slot_minutes")
        ),
        "time_off": list(
            TimeOff.objects.order_by("doctor__nmc_number", "first_date").values_list(
                "doctor__nmc_number", "first_date", "last_date"
            )
        ),
    }


def counts():
    return {
        model.__name__: model.objects.count()
        for model in (Department, Doctor, Patient, WeeklySchedule, TimeOff, Appointment, User)
    }


@pytest.mark.django_db
def test_creates_the_requested_amount_of_data():
    output = seed()

    assert Doctor.objects.count() == 3
    assert Patient.objects.count() == 60
    assert Appointment.objects.count() > 0
    assert "60 patients" in output


@pytest.mark.django_db
def test_most_patients_have_no_login():
    seed()

    with_login = Patient.objects.filter(user__isnull=False).count()
    assert 0 < with_login < Patient.objects.count() / 2


@pytest.mark.django_db
def test_statuses_and_fees_follow_the_rules():
    seed()
    now = datetime.datetime.combine(TODAY, datetime.time(12, 0), tzinfo=KATHMANDU)

    past = Appointment.objects.filter(starts_at__lt=now)
    future = Appointment.objects.filter(starts_at__gte=now)
    assert past.exists()
    assert future.exists()
    assert set(past.values_list("status", flat=True)) <= {"completed", "no_show", "cancelled"}
    assert set(future.values_list("status", flat=True)) <= {"booked", "confirmed"}
    for appointment in Appointment.objects.select_related("doctor"):
        assert appointment.fee_at_booking == appointment.doctor.consultation_fee


@pytest.mark.django_db
def test_every_appointment_sits_inside_a_working_slot():
    seed()

    schedules = {}
    for block in WeeklySchedule.objects.all():
        schedules.setdefault((block.doctor_id, block.weekday), []).append(block)
    for appointment in Appointment.objects.all():
        local = appointment.starts_at.astimezone(KATHMANDU)
        blocks = schedules[(appointment.doctor_id, local.weekday())]
        minutes = (appointment.ends_at - appointment.starts_at).total_seconds() / 60
        assert any(
            block.start_time <= local.time()
            and local.time() < block.end_time
            and block.slot_minutes == minutes
            for block in blocks
        )


@pytest.mark.django_db
def test_same_seed_gives_the_same_data():
    # Record numbers come from a sequence, which a rollback does not reset, so both runs
    # use --clear: it restarts the sequence at 1.
    seed(clear=True)
    first = snapshot()

    seed(clear=True)
    second = snapshot()

    assert first == second


@pytest.mark.django_db
def test_different_seed_gives_different_data():
    seed(clear=True)
    first = snapshot()

    seed(clear=True, seed=8)

    assert snapshot() != first


@pytest.mark.django_db
def test_clear_then_seed_gives_the_same_counts():
    seed()
    first = counts()

    seed(clear=True)

    assert counts() == first


@pytest.mark.django_db
def test_without_clear_it_refuses_to_add_a_second_copy():
    seed()
    before = counts()

    with pytest.raises(CommandError, match="--clear"):
        seed()

    assert counts() == before


def test_refuses_to_run_without_debug(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="DEBUG"):
        seed()


@pytest.mark.django_db
def test_refusing_without_debug_changes_nothing(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError):
        seed(clear=True)

    assert counts() == {name: 0 for name in counts()}


@pytest.mark.django_db
def test_it_is_atomic(monkeypatch):
    """If the last step fails, nothing from the earlier steps stays in the database."""

    def explode(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(Appointment.objects, "bulk_create", explode)

    with pytest.raises(RuntimeError):
        seed()

    assert counts() == {name: 0 for name in counts()}


@pytest.mark.django_db
def test_query_count_does_not_grow_with_the_number_of_patients():
    def queries_for(patients):
        # Each measurement starts from an empty database and is rolled back afterwards.
        with transaction.atomic():
            with CaptureQueriesContext(connection) as captured:
                seed(patients=patients)
            transaction.set_rollback(True)
        return len(captured)

    assert queries_for(50) == queries_for(500)
