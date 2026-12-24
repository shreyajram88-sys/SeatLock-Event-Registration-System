from django.urls import path

from search.views import EventSearchView

urlpatterns = [path("events/search", EventSearchView.as_view(), name="event-search")]
