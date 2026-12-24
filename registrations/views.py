from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.response import Response

from events.models import Event
from registrations.serializers import RegistrationSerializer
from registrations.services import register


class RegisterView(generics.GenericAPIView):
    serializer_class = RegistrationSerializer
    queryset = Event.objects.all()

    def post(self, request, pk):
        event = get_object_or_404(self.get_queryset(), pk=pk)
        registration = register(user_id=request.user.id, event_id=event.pk)
        return Response(self.get_serializer(registration).data, status=status.HTTP_201_CREATED)
