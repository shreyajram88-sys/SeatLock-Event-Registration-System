from rest_framework import filters
from rest_framework.exceptions import ValidationError

MAX_SEARCH_LENGTH = 100


class BoundedSearchFilter(filters.SearchFilter):
    """Each search word adds three ILIKE conditions, so the input must be capped."""

    search_description = f"Words to look for, up to {MAX_SEARCH_LENGTH} characters."

    def filter_queryset(self, request, queryset, view):
        if len(request.query_params.get(self.search_param, "")) > MAX_SEARCH_LENGTH:
            raise ValidationError(
                {self.search_param: [f"Use at most {MAX_SEARCH_LENGTH} characters."]}
            )
        return super().filter_queryset(request, queryset, view)
