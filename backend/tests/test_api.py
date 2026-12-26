import pytest

USER = {"X-User-Id": "u1", "X-Role": "user"}
ADMIN = {"X-User-Id": "a1", "X-Role": "admin"}


def test_admin_routes_require_admin_role(client):
    assert client.get("/admin/questions", headers=USER).status_code == 403


def test_requests_without_identity_are_rejected(client):
    assert client.get("/questions").status_code == 422


def test_response_carries_request_id(client):
    response = client.get("/admin/questions", headers={**USER, "X-Request-ID": "abc"})
    assert response.headers["X-Request-ID"] == "abc"


@pytest.mark.db
def test_health(client, database):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
