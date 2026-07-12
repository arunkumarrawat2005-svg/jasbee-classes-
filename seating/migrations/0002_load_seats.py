from django.db import migrations

# Positions extracted directly from the uploaded classroom seat plan
# (seat_plan.xlsx) — row/col are the exact grid cell coordinates from
# that sheet, so the on-screen map matches the real room layout.
SEAT_LAYOUT = [
    {"seat_number": 1, "row": 12, "col": 1}, {"seat_number": 2, "row": 11, "col": 1},
    {"seat_number": 3, "row": 10, "col": 1}, {"seat_number": 4, "row": 9, "col": 1},
    {"seat_number": 5, "row": 8, "col": 1}, {"seat_number": 6, "row": 7, "col": 1},
    {"seat_number": 7, "row": 6, "col": 1}, {"seat_number": 8, "row": 5, "col": 1},
    {"seat_number": 9, "row": 4, "col": 1}, {"seat_number": 10, "row": 3, "col": 1},
    {"seat_number": 11, "row": 1, "col": 1}, {"seat_number": 12, "row": 1, "col": 2},
    {"seat_number": 13, "row": 1, "col": 3}, {"seat_number": 14, "row": 1, "col": 4},
    {"seat_number": 15, "row": 1, "col": 5}, {"seat_number": 16, "row": 1, "col": 6},
    {"seat_number": 17, "row": 1, "col": 7}, {"seat_number": 18, "row": 1, "col": 8},
    {"seat_number": 19, "row": 1, "col": 9}, {"seat_number": 20, "row": 1, "col": 10},
    {"seat_number": 21, "row": 1, "col": 11}, {"seat_number": 22, "row": 1, "col": 12},
    {"seat_number": 23, "row": 1, "col": 13}, {"seat_number": 24, "row": 1, "col": 14},
    {"seat_number": 25, "row": 1, "col": 15}, {"seat_number": 26, "row": 3, "col": 15},
    {"seat_number": 27, "row": 4, "col": 15}, {"seat_number": 28, "row": 5, "col": 15},
    {"seat_number": 29, "row": 6, "col": 15}, {"seat_number": 30, "row": 7, "col": 15},
    {"seat_number": 31, "row": 8, "col": 15}, {"seat_number": 32, "row": 9, "col": 15},
    {"seat_number": 33, "row": 10, "col": 15}, {"seat_number": 34, "row": 11, "col": 15},
    {"seat_number": 35, "row": 12, "col": 15}, {"seat_number": 36, "row": 12, "col": 12},
    {"seat_number": 37, "row": 11, "col": 12}, {"seat_number": 38, "row": 10, "col": 12},
    {"seat_number": 39, "row": 9, "col": 12}, {"seat_number": 40, "row": 8, "col": 12},
    {"seat_number": 41, "row": 7, "col": 12}, {"seat_number": 42, "row": 6, "col": 12},
    {"seat_number": 43, "row": 5, "col": 12}, {"seat_number": 44, "row": 4, "col": 12},
    {"seat_number": 45, "row": 4, "col": 11}, {"seat_number": 46, "row": 5, "col": 11},
    {"seat_number": 47, "row": 6, "col": 11}, {"seat_number": 48, "row": 7, "col": 11},
    {"seat_number": 49, "row": 8, "col": 11}, {"seat_number": 50, "row": 9, "col": 11},
    {"seat_number": 51, "row": 10, "col": 11}, {"seat_number": 52, "row": 11, "col": 11},
    {"seat_number": 53, "row": 12, "col": 11}, {"seat_number": 54, "row": 12, "col": 9},
    {"seat_number": 55, "row": 11, "col": 9}, {"seat_number": 56, "row": 10, "col": 9},
    {"seat_number": 57, "row": 9, "col": 9}, {"seat_number": 58, "row": 8, "col": 9},
    {"seat_number": 59, "row": 7, "col": 9}, {"seat_number": 60, "row": 6, "col": 9},
    {"seat_number": 61, "row": 5, "col": 9}, {"seat_number": 62, "row": 5, "col": 8},
    {"seat_number": 63, "row": 6, "col": 8}, {"seat_number": 64, "row": 7, "col": 8},
    {"seat_number": 65, "row": 8, "col": 8}, {"seat_number": 66, "row": 9, "col": 8},
    {"seat_number": 67, "row": 10, "col": 8}, {"seat_number": 68, "row": 11, "col": 8},
    {"seat_number": 69, "row": 12, "col": 8}, {"seat_number": 70, "row": 12, "col": 5},
    {"seat_number": 71, "row": 11, "col": 5}, {"seat_number": 72, "row": 10, "col": 5},
    {"seat_number": 73, "row": 9, "col": 5}, {"seat_number": 74, "row": 8, "col": 5},
    {"seat_number": 75, "row": 7, "col": 5}, {"seat_number": 76, "row": 6, "col": 5},
    {"seat_number": 77, "row": 5, "col": 4}, {"seat_number": 78, "row": 6, "col": 4},
    {"seat_number": 79, "row": 7, "col": 4}, {"seat_number": 80, "row": 8, "col": 4},
    {"seat_number": 81, "row": 9, "col": 4}, {"seat_number": 82, "row": 10, "col": 4},
    {"seat_number": 83, "row": 11, "col": 4}, {"seat_number": 84, "row": 12, "col": 4},
]


def load_seats(apps, schema_editor):
    Seat = apps.get_model("seating", "Seat")
    Seat.objects.bulk_create(
        [Seat(**s) for s in SEAT_LAYOUT],
        ignore_conflicts=True,
    )


def remove_seats(apps, schema_editor):
    Seat = apps.get_model("seating", "Seat")
    Seat.objects.filter(
        seat_number__in=[s["seat_number"] for s in SEAT_LAYOUT]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("seating", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(load_seats, remove_seats),
    ]
