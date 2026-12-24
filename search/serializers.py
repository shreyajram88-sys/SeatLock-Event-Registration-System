from rest_framework import serializers

from events.serializers import EventSerializer
from search.services import MODES


class SearchParamsSerializer(serializers.Serializer):
    q = serializers.CharField(max_length=200)
    mode = serializers.ChoiceField(choices=MODES, default="hybrid")


class SearchResultSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(
        choices=MODES, help_text="keyword if the model could not be used."
    )
    results = EventSerializer(many=True)
