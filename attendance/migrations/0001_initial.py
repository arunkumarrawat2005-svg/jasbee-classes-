import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AttendanceRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField(default=django.utils.timezone.now)),
                ("status", models.CharField(
                    choices=[("PRESENT", "Present"), ("ABSENT", "Absent")],
                    default="PRESENT", max_length=10,
                )),
                ("marked_at", models.DateTimeField(auto_now=True)),
                ("notes", models.CharField(blank=True, default="", max_length=255)),
                ("marked_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="+", to=settings.AUTH_USER_MODEL,
                )),
                ("student", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="attendance_records", to="core.student",
                )),
            ],
            options={
                "ordering": ["-date", "student__name"],
            },
        ),
        migrations.AddIndex(
            model_name="attendancerecord",
            index=models.Index(fields=["date"], name="attendance__date_1a2b3c_idx"),
        ),
        migrations.AddIndex(
            model_name="attendancerecord",
            index=models.Index(fields=["student", "date"], name="attendance__student_4d5e6f_idx"),
        ),
        migrations.AlterUniqueTogether(
            name="attendancerecord",
            unique_together={("student", "date")},
        ),
    ]
