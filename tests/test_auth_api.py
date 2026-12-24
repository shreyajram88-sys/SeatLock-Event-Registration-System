from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from accounts.models import User

pytestmark = pytest.mark.django_db
BODY = {"name": "Asha", "email": "asha@example.com", "password": "s3cure-pass-91"}


@pytest.fixture
def client():
    return APIClient()


def register(client, **over):
    return client.post("/api/auth/register", {**BODY, **over}, format="json")


def login(client, email=BODY["email"], password=BODY["password"]):
    return client.post("/api/auth/login", {"email": email, "password": password}, format="json")


def test_register_returns_user_without_password(client):
    r = register(client)
    assert r.status_code == 201
    assert set(r.json()) == {"id", "name", "email", "role"}


def test_register_ignores_privileged_fields(client):
    register(client, role="organizer", is_staff=True, is_superuser=True)
    u = User.objects.get()
    assert (u.role, u.is_staff, u.is_superuser) == ("attendee", False, False)


def test_duplicate_email_any_case_is_400(client):
    register(client)
    r = register(client, email=" ASHA@Example.com ")
    assert r.status_code == 400 and "email" in r.json()["errors"]


def test_duplicate_that_slips_past_validation_is_400(client):
    register(client)
    # Simulate the race: the pre-check sees no existing user.
    with patch("accounts.serializers.email_taken", return_value=False):
        r = register(client)
    assert r.status_code == 400 and "email" in r.json()["errors"]


@pytest.mark.parametrize("body", [{}, {"email": None, "name": None, "password": None}, []])
def test_malformed_body_is_400(client, body):
    assert client.post("/api/auth/register", body, format="json").status_code == 400


def test_weak_password_is_400(client):
    assert register(client, password="123").status_code == 400


def test_login_ignores_email_case(client):
    register(client)
    r = login(client, email="ASHA@EXAMPLE.COM")
    assert r.status_code == 200 and {"access", "refresh"} <= set(r.json())


def test_wrong_password_is_401(client):
    register(client)
    assert login(client, password="nope-nope-nope").status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_and_refresh(client):
    register(client)
    tokens = login(client).json()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert client.get("/api/auth/me").json()["email"] == BODY["email"]
    r = client.post("/api/auth/refresh", {"refresh": tokens["refresh"]}, format="json")
    assert r.status_code == 200 and "access" in r.json()


def test_deactivated_user_token_is_401(client):
    register(client)
    access = login(client).json()["access"]
    User.objects.update(is_active=False)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("password", [" s3cure-pass-91", "s3cure-pass-91 "])
def test_password_with_edge_space_can_log_in(client, password):
    register(client, password=password)
    assert login(client, password=password).status_code == 200
