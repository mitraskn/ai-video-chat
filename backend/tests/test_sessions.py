# Logout and password change REALLY end a login: copied tokens, other devices
# and open call connections stop working (users.token_version, see auth.py).
import time
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.services import auth as auth_service
from app.services import signaling

PASSWORD = "Blue-Kettle-42"  # make_user's password (conftest.py)


@pytest.fixture(autouse=True)
def fresh_hub(monkeypatch):
    monkeypatch.setattr(signaling, "hub", signaling.SignalingHub())


def another_device(shared_portal, email, password=PASSWORD):
    """The same user logged in on a second device (own cookies)."""
    device = TestClient(app)
    device.portal = shared_portal
    assert device.post("/login", json={"email": email, "password": password}).status_code == 200
    return device


def with_cookie(shared_portal, token):
    """A client that only has a (copied) login cookie."""
    thief = TestClient(app)
    thief.portal = shared_portal
    thief.cookies.set(auth_service.COOKIE_NAME, token)
    return thief


def cookie_of(user_client):
    return user_client.cookies.get(auth_service.COOKIE_NAME)


# ---------- Logout ----------


def test_copied_token_stops_working_after_logout(make_user, shared_portal):
    alice = make_user("Alice")
    copied = cookie_of(alice.client)
    assert with_cookie(shared_portal, copied).get("/profile").status_code == 200  # works before

    alice.client.post("/logout")

    assert with_cookie(shared_portal, copied).get("/profile").status_code == 401


def test_logout_ends_the_login_on_all_devices(make_user, shared_portal):
    alice = make_user("Alice")
    phone = another_device(shared_portal, alice.email)

    alice.client.post("/logout")

    assert phone.get("/profile").status_code == 401
    # Logging in again works normally
    assert phone.post("/login", json={"email": alice.email, "password": PASSWORD}).status_code == 200
    assert phone.get("/profile").status_code == 200


def test_logout_without_a_valid_cookie_still_works(client, db_session):
    response = client.post("/logout")

    assert response.status_code == 200


def test_logout_only_ends_my_own_login(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")

    alice.client.post("/logout")

    assert bob.client.get("/profile").status_code == 200


# ---------- Password change ----------


def test_password_change_ends_other_logins_but_keeps_this_one(make_user, shared_portal):
    alice = make_user("Alice")
    phone = another_device(shared_portal, alice.email)
    copied = cookie_of(alice.client)

    response = alice.client.post(
        "/profile/change-password", json={"current_password": PASSWORD, "new_password": "Green-Lamp-77"}
    )

    assert response.status_code == 200
    assert alice.client.get("/profile").status_code == 200  # this browser got a fresh cookie
    assert phone.get("/profile").status_code == 401  # the other device is logged out
    assert with_cookie(shared_portal, copied).get("/profile").status_code == 401  # copies too


# ---------- Tokens ----------


def test_token_without_a_version_is_refused(make_user, shared_portal):
    alice = make_user("Alice")
    # A token like the ones made before versions existed (no "ver")
    old_style = auth_service._create_token(alice.id, auth_service.PURPOSE_ACCESS, timedelta(hours=1))

    assert with_cookie(shared_portal, old_style).get("/profile").status_code == 401


def test_token_carries_the_current_version(make_user, db_session):
    alice = make_user("Alice")

    payload = jwt.decode(cookie_of(alice.client), options={"verify_signature": False})

    assert payload["ver"] == 0
    alice.client.post("/logout")
    alice.client.post("/login", json={"email": alice.email, "password": PASSWORD})
    payload = jwt.decode(cookie_of(alice.client), options={"verify_signature": False})
    assert payload["ver"] == 1


# ---------- The call connection (WebSocket) ----------


def test_websocket_refuses_a_token_ended_by_logout(make_user, shared_portal):
    alice = make_user("Alice")
    copied = cookie_of(alice.client)
    alice.client.post("/logout")

    with pytest.raises(WebSocketDisconnect):
        with with_cookie(shared_portal, copied).websocket_connect("/ws") as ws:
            ws.receive_json()


def test_open_websocket_is_closed_on_logout(make_user, shared_portal):
    alice = make_user("Alice")
    phone = another_device(shared_portal, alice.email)

    with alice.client.websocket_connect("/ws") as ws:
        phone.post("/logout")  # logging out on ANY device ends all logins

        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4001


def test_open_websocket_is_closed_on_password_change(make_user):
    alice = make_user("Alice")

    with alice.client.websocket_connect("/ws") as ws:
        alice.client.post(
            "/profile/change-password", json={"current_password": PASSWORD, "new_password": "Green-Lamp-77"}
        )

        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4001


def test_logout_during_a_call_ends_the_call_for_the_other_person(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    request_id = alice.client.post("/friend-requests", json={"receiver_id": bob.id}).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")

    with alice.client.websocket_connect("/ws") as ws_a, bob.client.websocket_connect("/ws") as ws_b:
        ws_a.send_json({"type": "call_request", "to": bob.id, "call_type": "video"})
        call_id = ws_a.receive_json()["call_id"]
        ws_b.receive_json()  # incoming_call
        ws_b.send_json({"type": "call_accept", "call_id": call_id})
        ws_a.receive_json()  # call_accepted

        alice.client.post("/logout")

        ended = ws_b.receive_json()
        assert ended["type"] == "call_ended"
        assert ended["call_id"] == call_id


def test_websocket_closes_when_the_login_expires(make_user, monkeypatch):
    monkeypatch.setattr(auth_service, "TOKEN_LIFETIME", timedelta(seconds=2))
    alice = make_user("Alice")  # logs in with a 2-second token

    with alice.client.websocket_connect("/ws") as ws:
        started = time.monotonic()
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()  # nothing is sent: waits until the server closes it
    assert closed.value.code == 4001
    assert time.monotonic() - started < 5
