import pytest
from django.db import connection


@pytest.mark.django_db
def test_uses_postgresql():
    assert connection.vendor == "postgresql"
