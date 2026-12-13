from fastapi.testclient import TestClient

from app.main import app

# TestClient sends requests to the app directly, without starting a real server.
client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_rejects_wrong_method():
    # /health only allows GET, so POST should fail with 405 Method Not Allowed.
    response = client.post("/health")

    assert response.status_code == 405


def test_api_title_uses_app_name():
    assert app.title == "AI Video & Audio Chat API"
