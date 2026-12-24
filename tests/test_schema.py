def test_schema_lists_the_api(client, db):
    response = client.get("/api/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    assert {
        "/api/auth/register",
        "/api/events",
        "/api/events/{id}",
        "/api/events/{id}/cancel",
        "/api/events/{id}/register",
        "/api/registrations/me",
        "/api/registrations/{id}/cancel",
    } <= set(response.json()["paths"])
    register = response.json()["paths"]["/api/events/{id}/register"]["post"]
    assert ("Idempotency-Key", "header") in {(p["name"], p["in"]) for p in register["parameters"]}


def test_docs_page_is_public(client, db):
    assert client.get("/api/docs").status_code == 200


def test_schema_lists_registration_errors(client, db):
    response = client.get("/api/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    paths = response.json()["paths"]
    register = paths["/api/events/{id}/register"]["post"]["responses"]
    cancel = paths["/api/registrations/{id}/cancel"]["post"]["responses"]
    assert {"201", "400", "404", "409", "422"} <= set(register)
    assert {"200", "404", "409"} <= set(cancel)
