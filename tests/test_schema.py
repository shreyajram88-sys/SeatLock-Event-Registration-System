def test_schema_lists_the_api(client, db):
    response = client.get("/api/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    assert {
        "/api/auth/register",
        "/api/events",
        "/api/events/{id}",
        "/api/events/{id}/cancel",
    } <= set(response.json()["paths"])


def test_docs_page_is_public(client, db):
    assert client.get("/api/docs").status_code == 200
