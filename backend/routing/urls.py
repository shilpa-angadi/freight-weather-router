from django.urls import path

from .views import CorridorView, HealthView, PlanView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("plan/", PlanView.as_view(), name="plan"),
    path("corridor/", CorridorView.as_view(), name="corridor"),
]
