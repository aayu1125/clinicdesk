# Step (b) of 3: fill the new columns for the rows that already exist.
#
# Only historical models from apps.get_model() are used, never a direct import
# of clinic.models, so this file keeps working when the models change later.
from django.db import migrations
from django.db.models import OuterRef, Subquery


def fill_record_numbers(apps, schema_editor):
    """Give existing patients a number in a stable order: created_at, then id."""
    Patient = apps.get_model("clinic", "Patient")
    ids = list(
        Patient.objects.filter(record_number__isnull=True)
        .order_by("created_at", "id")
        .values_list("pk", flat=True)
    )
    with schema_editor.connection.cursor() as cursor:
        for pk in ids:
            cursor.execute("SELECT nextval('clinic_patient_record_seq')")
            number = cursor.fetchone()[0]
            Patient.objects.filter(pk=pk).update(record_number=number)


def clear_record_numbers(apps, schema_editor):
    Patient = apps.get_model("clinic", "Patient")
    Patient.objects.update(record_number=None)
    schema_editor.execute("ALTER SEQUENCE clinic_patient_record_seq RESTART WITH 1")


def fill_fees(apps, schema_editor):
    """Copy each doctor's current fee into their old appointments with ONE UPDATE."""
    Appointment = apps.get_model("clinic", "Appointment")
    Doctor = apps.get_model("clinic", "Doctor")
    current_fee = Doctor.objects.filter(pk=OuterRef("doctor_id")).values("consultation_fee")[:1]
    Appointment.objects.filter(fee_at_booking__isnull=True).update(
        fee_at_booking=Subquery(current_fee)
    )


def clear_fees(apps, schema_editor):
    Appointment = apps.get_model("clinic", "Appointment")
    Appointment.objects.update(fee_at_booking=None)


class Migration(migrations.Migration):
    dependencies = [
        ("clinic", "0004_patient_record_number_and_fee_optional"),
    ]

    operations = [
        migrations.RunPython(fill_record_numbers, clear_record_numbers),
        migrations.RunPython(fill_fees, clear_fees),
    ]
