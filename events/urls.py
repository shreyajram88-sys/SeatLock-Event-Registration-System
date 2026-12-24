from django.urls import path

from events.views import EventCancelView, EventDetailView, EventListView

urlpatterns = [
    path("events", EventListView.as_view(), name="event-list"),
    path("events/<int:pk>", EventDetailView.as_view(), name="event-detail"),
    path("events/<int:pk>/cancel", EventCancelView.as_view(), name="event-cancel"),
]
