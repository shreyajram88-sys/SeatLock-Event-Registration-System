from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from config.throttles import SearchThrottle
from search.serializers import SearchParamsSerializer, SearchResultSerializer
from search.services import search_events


class EventSearchView(generics.GenericAPIView):
    permission_classes = [AllowAny]
    # Embedding a query costs CPU, so this has its own, lower limit.
    throttle_classes = [SearchThrottle]
    serializer_class = SearchResultSerializer

    @extend_schema(parameters=[SearchParamsSerializer], responses=SearchResultSerializer)
    def get(self, request):
        params = SearchParamsSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        mode, events = search_events(params.validated_data["q"], params.validated_data["mode"])
        return Response(self.get_serializer({"mode": mode, "results": events}).data)
