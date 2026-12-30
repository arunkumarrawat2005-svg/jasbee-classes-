from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_duecancellation"),
    ]

    operations = [
        migrations.AddField(
            model_name="student",
            name="custom_cycle_days",
            field=models.PositiveIntegerField(
                blank=True,
                null=True,
                help_text=(
                    "Custom billing cycle length in days for this student (e.g. 7 for weekly, "
                    "90 for quarterly, 182 for half-yearly, 365 for yearly — any number works). "
                    "Leave blank to keep the default ~1-calendar-month cycle."
                ),
            ),
        ),
    ]
