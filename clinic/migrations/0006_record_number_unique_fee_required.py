# Step (c) of 3: now that every row has a value, make the columns required.
# This is a separate migration (a separate transaction) on purpose: PostgreSQL
# refuses to change a table's structure in the same transaction that just
# changed its rows.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("clinic", "0005_fill_record_numbers_and_fees"),
    ]

    operations = [
        migrations.AlterField(
            model_name="patient",
            name="record_number",
            field=models.PositiveIntegerField(editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name="appointment",
            name="fee_at_booking",
            field=models.DecimalField(decimal_places=2, editable=False, max_digits=7),
        ),
    ]
