from django.contrib import admin

from .models import Seat, SeatAssignment


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ("seat_number", "row", "col", "occupied_display")
    ordering = ("seat_number",)
    search_fields = ("seat_number",)

    @admin.display(boolean=True, description="Occupied")
    def occupied_display(self, obj):
        return obj.is_occupied


@admin.register(SeatAssignment)
class SeatAssignmentAdmin(admin.ModelAdmin):
    list_display = ("seat", "student", "course", "batch", "assigned_at", "assigned_by")
    search_fields = ("student__name", "student__student_id", "seat__seat_number")
    autocomplete_fields = ("student",)

    def save_model(self, request, obj, form, change):
        if not obj.assigned_by_id:
            obj.assigned_by = request.user
        super().save_model(request, obj, form, change)
