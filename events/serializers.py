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
