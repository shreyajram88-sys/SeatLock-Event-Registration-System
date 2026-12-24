from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.serializers import LoginSerializer, RefreshSerializer
from accounts.views import MeView, RegisterView
from config.throttles import LoginThrottle, RefreshThrottle

urlpatterns = [
    path("register", RegisterView.as_view(), name="register"),
    path(
        "login",
        TokenObtainPairView.as_view(
            serializer_class=LoginSerializer, throttle_classes=[LoginThrottle]
        ),
        name="login",
    ),
    path(
        "refresh",
        TokenRefreshView.as_view(
            serializer_class=RefreshSerializer, throttle_classes=[RefreshThrottle]
        ),
        name="refresh",
    ),
    path("me", MeView.as_view(), name="me"),
]
