# CORS: only the frontend at http://localhost:3000 may call the API from a browser.

FRONTEND = "http://localhost:3000"


def preflight(client, origin):
    # Browsers send this OPTIONS "preflight" request before a cross-origin JSON POST.
    return client.options(
        "/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_cors_allows_frontend_with_cookies(client):
    response = preflight(client, FRONTEND)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND
    assert response.headers["access-control-allow-credentials"] == "true"


def test_cors_rejects_other_origin(client):
    response = preflight(client, "http://evil.example.com")

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
