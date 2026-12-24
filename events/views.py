from django.utils import timezone
from rest_framework import filters, generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from events.models import Event
from events.pagination import EventPagination
from events.permissions import IsOrganizer
from events.serializers import EventSerializer, EventWriteSerializer


class EventListView(generics.ListAPIView):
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


    def get_permissions(self):
        return [IsOrganizer()] if self.request.method == "POST" else [AllowAny()]

    def post(self, request):
        serializer = EventWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = serializer.save(organizer=request.user)
        return Response(EventSerializer(event).data, status=status.HTTP_201_CREATED)


class EventDetailView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = EventSerializer
    queryset = Event.objects.select_related("organizer")
