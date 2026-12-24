from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from accounts.models import User
from events.models import Event


class OrganizerSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "name"]


class EventSerializer(serializers.ModelSerializer):
    organizer = OrganizerSerializer(read_only=True)
    remaining_seats = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id",
            "title",
            "description",
            "date_time",
            "location",
            "capacity",
            "remaining_seats",
            "status",
            "organizer",
        ]
        read_only_fields = fields

    def get_remaining_seats(self, event) -> int:
        return event.capacity - event.confirmed_count


class FutureDateTimeField(serializers.DateTimeField):
    """A datetime that states its UTC offset and lies in the future."""

    default_error_messages = {
        "no_offset": "Include a UTC offset, for example 2030-05-01T18:00:00+05:30.",
        "past": "The event must be in the future.",
    }

    def to_internal_value(self, value):
        result = super().to_internal_value(value)
        # DRF would silently read a time with no offset as UTC.
        if parse_datetime(value).tzinfo is None:
            self.fail("no_offset")
        if result <= timezone.now():
            self.fail("past")
        return result


class EventWriteSerializer(serializers.ModelSerializer):
    date_time = FutureDateTimeField()
    capacity = serializers.IntegerField(min_value=1, max_value=100_000)

    class Meta:
        model = Event
        fields = ["title", "description", "date_time", "location", "capacity"]
        extra_kwargs = {"description": {"max_length": 5000}}
