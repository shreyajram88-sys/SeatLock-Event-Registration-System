from rest_framework.permissions import BasePermission

from accounts.models import User


class IsOrganizer(BasePermission):
    message = "Only organizers can do this."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == User.Role.ORGANIZER)
