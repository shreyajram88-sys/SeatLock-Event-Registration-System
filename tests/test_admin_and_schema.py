import pytest

pytestmark = pytest.mark.django_db

WRONG = {"username": "nobody@example.com", "password": "wrong-password"}


def test_eleventh_admin_login_in_a_minute_is_429(client):
    assert {client.post("/admin/login/", WRONG).status_code for _ in range(10)} == {200}
    response = client.post("/admin/login/", WRONG)
    assert response.status_code == 429 and response.json()["code"] == "throttled"
    assert int(response["Retry-After"]) > 0


def test_opening_the_admin_login_page_is_not_limited(client):
    assert {client.get("/admin/login/").status_code for _ in range(15)} == {200}


def test_every_api_operation_documents_429(client):
    schema = client.get("/api/schema", headers={"Accept": "application/json"}).json()
    operations = [op for path in schema["paths"].values() for op in path.values()]
    assert operations and all("429" in op["responses"] for op in operations)
