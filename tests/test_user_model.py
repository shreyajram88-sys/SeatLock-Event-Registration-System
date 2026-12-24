import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction

from accounts.models import User

pytestmark = pytest.mark.django_db


def make(email="asha@example.com", **extra):
    return User.objects.create_user(email=email, name="Asha", password="s3cure-pass-91", **extra)


def test_defaults_to_attendee_and_hashes_password():
    user = make()
    assert user.role == "attendee"
    assert user.password != "s3cure-pass-91" and user.check_password("s3cure-pass-91")


def test_email_is_trimmed_and_lowercased():
    assert make("  Asha@Example.COM ").email == "asha@example.com"


def test_database_rejects_same_email_in_other_case():
    make()
    other = make("other@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=other.pk).update(email="ASHA@example.com")


def test_database_rejects_unknown_role():
    user = make()
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(role="admin")


def test_make_organizer_promotes_user():
    user = make()
    call_command("make_organizer", "ASHA@example.com")
    user.refresh_from_db()
    assert user.role == "organizer"


def test_make_organizer_unknown_email_fails():
    with pytest.raises(CommandError):
        call_command("make_organizer", "nobody@example.com")
