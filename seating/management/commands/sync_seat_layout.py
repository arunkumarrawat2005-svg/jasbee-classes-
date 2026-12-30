import importlib

from django.core.management.base import BaseCommand
from django.db import transaction

from seating.models import Seat


class Command(BaseCommand):
    """
    Forces the Seat table's row/col grid positions to exactly match the
    canonical layout from seat_plan.xlsx (the same data seating's
    0002_load_seats migration seeds on a fresh database). Use this if a
    live database's seats table was already populated before that
    migration existed (or was ever hand-edited) and the on-screen map
    doesn't visually match the uploaded Excel file — this does NOT touch
    student assignments, only each seat's position on the grid.

    Safe to run any time: it only updates seat_number/row/col. Existing
    SeatAssignment rows are untouched (they reference seats by ID, not
    position), so nobody's currently-assigned seat is affected. Extra
    seat numbers that exist in the database but aren't in the canonical
    84-seat layout are reported, never auto-deleted — use --prune-extra
    to remove ones that are currently unoccupied.
    """

    help = "Force the Seat table's grid positions to exactly match seat_plan.xlsx."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune-extra", action="store_true",
            help="Delete any seat numbers not in the canonical layout, but only if unoccupied.",
        )

    def handle(self, *args, **options):
        seat_layout_module = importlib.import_module("seating.migrations.0002_load_seats")
        canonical = seat_layout_module.SEAT_LAYOUT
        canonical_numbers = {entry["seat_number"] for entry in canonical}

        created = updated = unchanged = 0

        with transaction.atomic():
            for entry in canonical:
                existing = Seat.objects.filter(seat_number=entry["seat_number"]).first()
                if existing is None:
                    created += 1
                elif existing.row != entry["row"] or existing.col != entry["col"]:
                    updated += 1
                else:
                    unchanged += 1

                Seat.objects.update_or_create(
                    seat_number=entry["seat_number"],
                    defaults={"row": entry["row"], "col": entry["col"]},
                )

        extras = Seat.objects.exclude(seat_number__in=canonical_numbers)
        extra_count = extras.count()
        pruned = 0
        if extra_count and options["prune_extra"]:
            for seat in extras:
                if hasattr(seat, "assignment"):
                    self.stdout.write(self.style.WARNING(
                        f"Skipping seat {seat.seat_number} — currently occupied, not deleting."
                    ))
                    continue
                seat.delete()
                pruned += 1

        self.stdout.write(self.style.SUCCESS(
            f"Seat layout synced: {created} created, {updated} repositioned, "
            f"{unchanged} already correct."
        ))
        if extra_count:
            msg = f"{extra_count} seat number(s) exist outside the canonical 84-seat layout"
            msg += f", {pruned} pruned." if options["prune_extra"] else " (rerun with --prune-extra to remove unoccupied ones)."
            self.stdout.write(self.style.WARNING(msg))
