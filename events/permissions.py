from rest_framework.permissions import BasePermission

from accounts.models import User


class IsOrganizer(BasePermission):
    message = "Only organizers can do this."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == User.Role.ORGANIZER)


class IsEventOwner(BasePermission):
    message = "Only the event's organizer can change it."

    def has_object_permission(self, request, view, event):
        return event.organizer_id == request.user.id
