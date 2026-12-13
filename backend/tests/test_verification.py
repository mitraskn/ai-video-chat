import logging
import re
from datetime import datetime, timedelta, timezone

import jwt

from app.models.user import User
from app.services import auth as auth_service
from app.services import email as email_service

SIGNUP = {"name": "Alice", "email": "alice@example.com", "password": "Blue-Kettle-42"}
LOGIN = {"email": "alice@example.com", "password": "Blue-Kettle-42"}
RESEND_MESSAGE = {"detail": "If that email is registered and not yet verified, we sent a new link."}


def link_from(email):
    """Find the verification link in a (fake) sent email."""
    match = re.search(r"http\S+/verify\?token=\S+", email["body"])
    assert match, "no verification link in the email"
    return match.group(0)


def open_link(client, link):
    # Only the path + query go to the TestClient; don't follow the redirect,
    # so we can check where it points.
    path = link.replace("http://backend.test", "")
    return client.get(path, follow_redirects=False)


def get_alice(db_session):
    db_session.expire_all()  # re-read from the database (the endpoint changed it)
    return db_session.query(User).filter_by(email="alice@example.com").one()


# ---------- Email on sign-up ----------


def test_signup_sends_verification_email(client, sent_emails):
    client.post("/signup", json=SIGNUP)

    assert len(sent_emails) == 1
    email = sent_emails[0]
    assert email["to"] == "alice@example.com"
    assert email["subject"] == "Verify your email"
    assert "Hi Alice" in email["body"]
    assert link_from(email).startswith("http://backend.test/verify?token=")


def test_signup_succeeds_when_email_fails(client, monkeypatch, caplog):
    def broken_send_email(to, subject, body):
        raise ConnectionRefusedError("mail server is down")

    monkeypatch.setattr(email_service, "send_email", broken_send_email)

    with caplog.at_level(logging.ERROR):
        response = client.post("/signup", json=SIGNUP)

    assert response.status_code == 201
    assert "Could not send verification email" in caplog.text


def test_new_user_is_not_verified(client, db_session):
    client.post("/signup", json=SIGNUP)

    assert get_alice(db_session).is_verified is False


# ---------- GET /verify ----------


def test_valid_link_verifies_user(client, db_session, sent_emails):
    client.post("/signup", json=SIGNUP)

    response = open_link(client, link_from(sent_emails[0]))

    assert response.status_code == 303
    assert response.headers["location"] == "http://frontend.test/login?verified=1"
    assert get_alice(db_session).is_verified is True


def test_verified_user_can_log_in(client, sent_emails):
    client.post("/signup", json=SIGNUP)
    open_link(client, link_from(sent_emails[0]))

    response = client.post("/login", json=LOGIN)

    assert response.status_code == 200
    assert response.json()["is_verified"] is True


def test_link_clicked_twice_still_ok(client, sent_emails):
    client.post("/signup", json=SIGNUP)
    link = link_from(sent_emails[0])
    open_link(client, link)

    response = open_link(client, link)

    assert response.headers["location"] == "http://frontend.test/login?verified=1"


def test_fake_token_fails(client, db_session):
    client.post("/signup", json=SIGNUP)

    response = client.get("/verify?token=not-a-real-token", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "http://frontend.test/login?verified=0"
    assert get_alice(db_session).is_verified is False


def test_expired_token_fails(client, db_session):
    client.post("/signup", json=SIGNUP)
    alice = get_alice(db_session)
    expired = jwt.encode(
        {
            "sub": str(alice.id),
            "purpose": "verify",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
        },
        auth_service._get_secret(),
        algorithm="HS256",
    )

    response = client.get(f"/verify?token={expired}", follow_redirects=False)

    assert response.headers["location"] == "http://frontend.test/login?verified=0"
    assert get_alice(db_session).is_verified is False


def test_login_token_cannot_verify(client, db_session):
    # A token made for login (purpose "access") must not verify an email
    client.post("/signup", json=SIGNUP)
    access_token = auth_service.create_access_token(get_alice(db_session).id, 0)

    response = client.get(f"/verify?token={access_token}", follow_redirects=False)

    assert response.headers["location"] == "http://frontend.test/login?verified=0"
    assert get_alice(db_session).is_verified is False


def test_token_for_deleted_user_fails(client):
    token = auth_service.create_verification_token(9999)

    response = client.get(f"/verify?token={token}", follow_redirects=False)

    assert response.headers["location"] == "http://frontend.test/login?verified=0"


def test_verify_token_lasts_24_hours():
    token = auth_service.create_verification_token(1)
    payload = jwt.decode(token, auth_service._get_secret(), algorithms=["HS256"])

    expires = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    expected = datetime.now(timezone.utc) + timedelta(hours=24)
    assert abs((expires - expected).total_seconds()) < 60
    assert payload["purpose"] == "verify"


# ---------- POST /resend-verification ----------


def test_resend_sends_new_working_link(client, db_session, sent_emails):
    client.post("/signup", json=SIGNUP)

    response = client.post("/resend-verification", json={"email": "ALICE@example.com"})

    assert response.status_code == 200
    assert response.json() == RESEND_MESSAGE
    assert len(sent_emails) == 2  # sign-up email + the resent one
    assert sent_emails[1]["to"] == "alice@example.com"

    open_link(client, link_from(sent_emails[1]))
    assert get_alice(db_session).is_verified is True


def test_resend_unknown_email_same_message(client, sent_emails):
    response = client.post("/resend-verification", json={"email": "nobody@example.com"})

    assert response.status_code == 200
    assert response.json() == RESEND_MESSAGE  # doesn't reveal that the email is unknown
    assert sent_emails == []


def test_resend_already_verified_sends_nothing(client, sent_emails):
    client.post("/signup", json=SIGNUP)
    open_link(client, link_from(sent_emails[0]))

    response = client.post("/resend-verification", json={"email": "alice@example.com"})

    assert response.json() == RESEND_MESSAGE
    assert len(sent_emails) == 1  # only the original sign-up email


def test_resend_invalid_email_422(client):
    response = client.post("/resend-verification", json={"email": "not-an-email"})

    assert response.status_code == 422
