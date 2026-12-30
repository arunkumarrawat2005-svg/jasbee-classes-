from django.urls import path

from . import views

urlpatterns = [
    path("", views.seat_map, name="seat_map"),
    path("assign/<int:seat_id>/", views.assign_seat, name="assign_seat"),
    path("unassign/<int:seat_id>/", views.unassign_seat, name="unassign_seat"),
    path("export/", views.seat_plan_export, name="seat_plan_export"),
    path("import/", views.seat_plan_import, name="seat_plan_import"),
]
