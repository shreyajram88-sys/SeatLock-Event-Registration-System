from django.urls import path

from registrations.views import RegisterView

urlpatterns = [
    path("events/<int:pk>/register", RegisterView.as_view(), name="event-register"),
]
