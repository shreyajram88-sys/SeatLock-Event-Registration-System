from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Give an existing user the organizer role."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email, **options):
        try:
            user = User.objects.get_by_natural_key(email)
        except User.DoesNotExist:
            raise CommandError(f"No user with email {email}") from None
        user.role = User.Role.ORGANIZER
        user.save(update_fields=["role"])
        self.stdout.write(self.style.SUCCESS(f"{user.email} is now an organizer"))
