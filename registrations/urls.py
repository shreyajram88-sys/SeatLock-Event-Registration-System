from django.urls import path

from registrations.views import CancelRegistrationView, MyRegistrationsView, RegisterView

urlpatterns = [
    path("events/<int:pk>/register", RegisterView.as_view(), name="event-register"),
    path("registrations/me", MyRegistrationsView.as_view(), name="my-registrations"),
    path(
        "registrations/<int:pk>/cancel",
        CancelRegistrationView.as_view(),
        name="registration-cancel",
    ),
]
