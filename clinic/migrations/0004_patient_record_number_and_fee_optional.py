# Step (a) of 3 for Patient.record_number and Appointment.fee_at_booking.
#
# Both columns are added as optional here, so this step is quick and safe even
# when the tables already hold rows. Migration 0005 fills them in, and 0006
# makes them required (and the record number unique).
#
# record_number is stored as a whole number, not as the text "CD-000123".
# Reason: the display format (prefix and width) can change later without
# rewriting every row, sorting stays numeric, and Patient.record_label builds
# the text people see.
#
# New numbers come from a PostgreSQL sequence, not from max() + 1. Two requests
# at the same moment can never get the same value. Gaps are fine, duplicates
# are not.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("clinic", "0003_appointments"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE SEQUENCE clinic_patient_record_seq START 1",
            reverse_sql="DROP SEQUENCE clinic_patient_record_seq",
        ),
        migrations.AddField(
            model_name="patient",
            name="record_number",
            field=models.PositiveIntegerField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name="appointment",
            name="fee_at_booking",
            field=models.DecimalField(decimal_places=2, editable=False, max_digits=7, null=True),
        ),
    ]
