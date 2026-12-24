from rest_framework import serializers

from events.models import Event
from registrations.models import Registration


class RegisteredEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = Event
        fields = ["id", "title", "date_time", "location", "status"]


class RegistrationSerializer(serializers.ModelSerializer):
    event = RegisteredEventSerializer(read_only=True)

    class Meta:
        model = Registration
        fields = ["id", "status", "registered_at", "event"]
        read_only_fields = fields


class ErrorSerializer(serializers.Serializer):
    """Shape of an error body, used by the API docs."""

    detail = serializers.CharField()
    code = serializers.CharField()
    errors = serializers.DictField(required=False, help_text="Only when code is invalid.")
