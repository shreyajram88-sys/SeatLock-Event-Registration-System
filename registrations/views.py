from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.response import Response

from events.models import Event
from events.pagination import EventPagination
from registrations.idempotency import fingerprint_of, run_idempotent
from registrations.models import Registration
from registrations.serializers import RegistrationSerializer
from registrations.services import cancel_registration, register


class RegisterView(generics.GenericAPIView):
    serializer_class = RegistrationSerializer
    queryset = Event.objects.all()

    def post(self, request, pk):
        event = get_object_or_404(self.get_queryset(), pk=pk)

        def operation():
            registration = register(user_id=request.user.id, event_id=event.pk)
            return status.HTTP_201_CREATED, self.get_serializer(registration).data

        key = request.headers.get("Idempotency-Key")
        if key is None:
            code, body = operation()
            return Response(body, status=code)

        code, body, replayed = run_idempotent(
            user_id=request.user.id,
            key=key,
            fingerprint=fingerprint_of(request),
            operation=operation,
        )
        headers = {"Idempotent-Replayed": "true"} if replayed else None
        return Response(body, status=code, headers=headers)


class MyRegistrationsView(generics.ListAPIView):
    serializer_class = RegistrationSerializer
    pagination_class = EventPagination

    def get_queryset(self):
        return (
            Registration.objects.filter(user_id=self.request.user.id)
            .select_related("event")
            .order_by("-registered_at", "-id")
        )


class CancelRegistrationView(generics.GenericAPIView):
    serializer_class = RegistrationSerializer

    def post(self, request, pk):
        try:
            registration = cancel_registration(user_id=request.user.id, registration_id=pk)
        except Registration.DoesNotExist:
            raise Http404 from None
        return Response(self.get_serializer(registration).data)
