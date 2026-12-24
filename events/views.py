from django.utils import timezone
from rest_framework import filters, generics
from rest_framework.permissions import AllowAny

from events.models import Event
from events.pagination import EventPagination
from events.serializers import EventSerializer


class EventListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = EventSerializer
    pagination_class = EventPagination
    filter_backends = [filters.SearchFilter]
    search_fields = ["title", "description", "location"]

    def get_queryset(self):
        return (
            Event.objects.filter(status=Event.Status.ACTIVE, date_time__gt=timezone.now())
            .select_related("organizer")
            .order_by("date_time", "id")
        )


class EventDetailView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = EventSerializer
    queryset = Event.objects.select_related("organizer")
