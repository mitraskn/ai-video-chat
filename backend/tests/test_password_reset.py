# Forgot password: POST /forgot-password emails a reset link, POST /reset-password
# sets the new password. The link expires (30 min) and works only once.
import logging
import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from starlette.websockets import WebSocketDisconnect

from app.models.user import User
from app.services import auth as auth_service
from app.services import email as email_service
from app.services import rate_limit, signaling

PASSWORD = "Blue-Kettle-42"  # make_user's password (conftest.py)
NEW_PASSWORD = "Green-Lamp-77"
FORGOT_MESSAGE = {"detail": "If an account exists for this email, we sent a reset link"}


@pytest.fixture(autouse=True)
def fresh_hub(monkeypatch):
    monkeypatch.setattr(signaling, "hub", signaling.SignalingHub())


def forgot(client, email):
    return client.post("/forgot-password", json={"email": email})


def reset(client, token, password=NEW_PASSWORD):
    return client.post("/reset-password", json={"token": token, "new_password": password})


def login(client, email, password):
    return client.post("/login", json={"email": email, "password": password})


def token_from(email):
    """The token inside the reset link of a (fake) sent email."""
    match = re.search(r"http\S+/reset-password\?token=\S+", email["body"])
    assert match, "no reset link in the email"
    return parse_qs(urlparse(match.group(0)).query)["token"][0]


def reset_token_for(client, user, sent_emails):
    """Ask for a reset email for the user and return the token from its link."""
    sent_emails.clear()
    assert forgot(client, user.email).status_code == 200
    return token_from(sent_emails[-1])


# ---------- POST /forgot-password ----------


def test_forgot_password_sends_reset_email(client, make_user, sent_emails):
    alice = make_user("Alice")
    sent_emails.clear()

    response = forgot(client, "Alice@Example.com")  # capitals don't matter

    assert response.status_code == 200
    assert response.json() == FORGOT_MESSAGE
    assert len(sent_emails) == 1
    email = sent_emails[0]
    assert email["to"] == alice.email
    assert email["subject"] == "Reset your password"
    assert "Hi Alice" in email["body"]
    assert "30 minutes" in email["body"]
    # The link opens the FRONTEND page with the form
    assert re.search(r"http://frontend\.test/reset-password\?token=\S+", email["body"])


def test_forgot_password_unknown_email_same_reply_no_email(client, sent_emails):
    response = forgot(client, "nobody@example.com")

    assert response.status_code == 200
    assert response.json() == FORGOT_MESSAGE  # exactly the same reply as for a real account
    assert sent_emails == []


def test_forgot_password_rejects_invalid_email(client):
    assert forgot(client, "not-an-email").status_code == 422


def test_forgot_password_succeeds_when_email_fails(client, make_user, monkeypatch, caplog):
    alice = make_user("Alice")

    def broken_send_email(to, subject, body):
        raise ConnectionRefusedError("mail server is down")

    monkeypatch.setattr(email_service, "send_email", broken_send_email)

    with caplog.at_level(logging.ERROR):
        response = forgot(client, alice.email)

    assert response.status_code == 200
    assert "Could not send password reset email" in caplog.text


# ---------- POST /reset-password: success ----------


def test_reset_password_changes_the_password(client, make_user, sent_emails):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)

    response = reset(client, token)

    assert response.status_code == 200
    assert login(client, alice.email, NEW_PASSWORD).status_code == 200
    assert login(client, alice.email, PASSWORD).status_code == 401


def test_password_is_stored_hashed(client, make_user, sent_emails, db_session):
    alice = make_user("Alice")
    reset(client, reset_token_for(client, alice, sent_emails))

    db_session.expire_all()
    user = db_session.get(User, alice.id)
    assert user.password_hash != NEW_PASSWORD
    assert user.password_hash.startswith("$2")  # a bcrypt hash


def test_reset_ends_all_old_logins(client, make_user, sent_emails):
    alice = make_user("Alice")  # alice.client is logged in
    assert alice.client.get("/profile").status_code == 200

    reset(client, reset_token_for(client, alice, sent_emails))

    assert alice.client.get("/profile").status_code == 401


def test_reset_closes_open_call_connection(client, make_user, sent_emails):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)

    with alice.client.websocket_connect("/ws") as ws:
        reset(client, token)

        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4001


def test_reset_verifies_an_unverified_user(client, make_user, sent_emails, db_session):
    # The link came from their inbox, so they own the email
    alice = make_user("Alice", verified=False)
    assert login(client, alice.email, PASSWORD).status_code == 403

    reset(client, reset_token_for(client, alice, sent_emails))

    assert login(client, alice.email, NEW_PASSWORD).status_code == 200


# ---------- POST /reset-password: the link ----------


def test_reset_link_works_only_once(client, make_user, sent_emails):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)
    assert reset(client, token).status_code == 200

    response = reset(client, token, "Another-Pass-99")

    assert response.status_code == 400
    assert response.json() == {"detail": "Link invalid or expired"}
    assert login(client, alice.email, NEW_PASSWORD).status_code == 200  # unchanged


def test_reset_link_expires(client, make_user, sent_emails, monkeypatch):
    monkeypatch.setattr(auth_service, "RESET_TOKEN_LIFETIME", timedelta(seconds=-1))  # already expired
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)

    response = reset(client, token)

    assert response.status_code == 400
    assert response.json() == {"detail": "Link invalid or expired"}
    assert login(client, alice.email, PASSWORD).status_code == 200  # old password still works


def test_reset_link_lifetime_is_30_minutes():
    assert auth_service.RESET_TOKEN_LIFETIME == timedelta(minutes=30)


def test_logout_cancels_unused_reset_link(client, make_user, sent_emails):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)

    alice.client.post("/logout")

    assert reset(client, token).status_code == 400


def test_using_one_link_cancels_the_other_links(client, make_user, sent_emails):
    # Two links asked for; using the first one makes the second one unusable too
    alice = make_user("Alice")
    first = reset_token_for(client, alice, sent_emails)
    rate_limit.FORGOT_PER_EMAIL.forget(alice.email)  # skip the "1 email per 2 min" wait
    second = reset_token_for(client, alice, sent_emails)

    assert reset(client, first).status_code == 200
    assert reset(client, second, "Another-Pass-99").status_code == 400


@pytest.mark.parametrize("token", ["", "garbage", "a.b.c"])
def test_reset_rejects_bad_token(client, make_user, token):
    make_user("Alice")

    response = reset(client, token)

    assert response.status_code == 400
    assert response.json() == {"detail": "Link invalid or expired"}


def test_login_or_verify_token_is_not_a_reset_token(client, make_user, db_session):
    alice = make_user("Alice")
    user = db_session.get(User, alice.id)

    login_token = auth_service.create_access_token(user.id, user.token_version)
    verify_token = auth_service.create_verification_token(user.id)

    assert reset(client, login_token).status_code == 400
    assert reset(client, verify_token).status_code == 400


def test_signed_reset_token_with_bad_user_id_fails(client):
    # Correctly signed, right purpose, but "sub" is not a user id
    token = jwt.encode(
        {"sub": "not-a-number", "purpose": "reset", "ver": 0, "exp": 9999999999},
        auth_service._get_secret(),
        algorithm=auth_service.ALGORITHM,
    )

    assert reset(client, token).status_code == 400


def test_reset_token_is_not_a_login_token(client, make_user, sent_emails):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)

    assert auth_service.read_access_token(token) is None


def test_reset_for_deleted_user_fails(client, make_user, sent_emails, db_session):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)
    db_session.delete(db_session.get(User, alice.id))
    db_session.commit()

    assert reset(client, token).status_code == 400


# ---------- POST /reset-password: password rules (same as sign-up) ----------


@pytest.mark.parametrize(
    "password",
    [
        "short1!",  # too short
        "password123",  # too common
        "x" * 73,  # longer than 72 bytes
    ],
)
def test_reset_rejects_weak_password(client, make_user, sent_emails, password):
    alice = make_user("Alice")
    token = reset_token_for(client, alice, sent_emails)

    assert reset(client, token, password).status_code == 422
    # The link was NOT used up by a refused password
    assert reset(client, token).status_code == 200


def test_reset_rejects_password_with_email_name(client, make_user, sent_emails):
    alice = make_user("Alice")  # alice@example.com
    token = reset_token_for(client, alice, sent_emails)

    response = reset(client, token, "alice-kettle-42")

    assert response.status_code == 400
    assert response.json() == {"detail": "Password must not contain your email name"}
    assert login(client, alice.email, PASSWORD).status_code == 200  # unchanged
