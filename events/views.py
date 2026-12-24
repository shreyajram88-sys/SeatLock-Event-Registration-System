from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from events.filters import BoundedSearchFilter
from events.models import Event
from events.pagination import EventPagination
from events.permissions import IsEventOwner, IsOrganizer
from events.serializers import EventSerializer, EventWriteSerializer
from events.services import cancel_event, update_event


class EventListView(generics.ListAPIView):
    serializer_class = EventSerializer
    pagination_class = EventPagination
    filter_backends = [BoundedSearchFilter]
    search_fields = ["title", "description", "location"]

    def get_queryset(self):
        return (
            Event.objects.filter(status=Event.Status.ACTIVE, date_time__gt=timezone.now())
            .select_related("organizer")
            .order_by("date_time", "id")
        )


    def get_permissions(self):
        return [IsOrganizer()] if self.request.method == "POST" else [AllowAny()]

    @extend_schema(request=EventWriteSerializer, responses={201: EventSerializer})
    def post(self, request):
        serializer = EventWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = serializer.save(organizer=request.user)
        return Response(EventSerializer(event).data, status=status.HTTP_201_CREATED)


class EventDetailView(generics.RetrieveAPIView):
    serializer_class = EventSerializer
    queryset = Event.objects.select_related("organizer")

    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsOrganizer(), IsEventOwner()]
        return [AllowAny()]

    @extend_schema(request=EventWriteSerializer, responses=EventSerializer)
    def patch(self, request, pk):
        event = self.get_object()
        serializer = EventWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_event(event_id=event.pk, changes=serializer.validated_data)
        return Response(EventSerializer(updated).data)


class EventCancelView(generics.GenericAPIView):
    permission_classes = [IsOrganizer, IsEventOwner]
    serializer_class = EventSerializer
    queryset = Event.objects.all()

    @extend_schema(request=None, responses=EventSerializer)
    def post(self, request, pk):
        event = cancel_event(event_id=self.get_object().pk)
        return Response(EventSerializer(event).data)
