# Limits on login, sign-up, resend-verification, change-password and forgot/reset password (app/services/rate_limit.py).
# Time is simulated (a fake clock), so "15 minutes later" takes no real time.
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.user import User
from app.services import rate_limit

PASSWORD = "Blue-Kettle-42"  # make_user's password (conftest.py)


@pytest.fixture
def clock(monkeypatch):
    """A fake clock for the limiter: call clock.advance(seconds) to move time on."""

    class Clock:
        now = 1000.0

        def advance(self, seconds):
            self.now += seconds

    fake = Clock()
    monkeypatch.setattr(rate_limit, "_now", lambda: fake.now)
    return fake


def login(client, email, password):
    return client.post("/login", json={"email": email, "password": password})


def signup(client, n):
    return client.post("/signup", json={"name": f"User {n}", "email": f"user{n}@example.com", "password": PASSWORD})


def test_the_limits(clock):
    # The real numbers (the other tests make some smaller, to run faster)
    assert (rate_limit.LOGIN_FAILURES_PER_ACCOUNT.max_events, rate_limit.LOGIN_FAILURES_PER_ACCOUNT.window_seconds) == (5, 900)
    assert (rate_limit.LOGIN_FAILURES_PER_IP.max_events, rate_limit.LOGIN_FAILURES_PER_IP.window_seconds) == (30, 900)
    assert rate_limit.PASSWORD_CHANGE_FAILURES_PER_USER.max_events == 5
    assert (rate_limit.RESEND_PER_EMAIL.max_events, rate_limit.RESEND_PER_EMAIL.window_seconds) == (1, 120)
    assert (rate_limit.RESEND_PER_IP.max_events, rate_limit.RESEND_PER_IP.window_seconds) == (10, 900)
    assert (rate_limit.SIGNUPS_PER_IP.max_events, rate_limit.SIGNUPS_PER_IP.window_seconds) == (20, 600)
    assert (rate_limit.FORGOT_PER_EMAIL.max_events, rate_limit.FORGOT_PER_EMAIL.window_seconds) == (1, 120)
    assert (rate_limit.FORGOT_PER_IP.max_events, rate_limit.FORGOT_PER_IP.window_seconds) == (10, 900)
    assert (rate_limit.RESET_PER_IP.max_events, rate_limit.RESET_PER_IP.window_seconds) == (20, 900)


# ---------- Login: per account ----------


def test_account_is_locked_after_5_wrong_passwords(client, make_user, clock):
    alice = make_user("Alice")

    for _ in range(5):
        assert login(client, alice.email, "wrong-password").status_code == 401

    # Locked: even the RIGHT password is refused for now
    response = login(client, alice.email, PASSWORD)
    assert response.status_code == 429
    assert response.json()["detail"] == "Too many failed logins. Try again in 15 min."
    assert int(response.headers["Retry-After"]) == 900

    # 15 minutes later the account works again
    clock.advance(901)
    assert login(client, alice.email, PASSWORD).status_code == 200


def test_right_password_clears_the_failures(client, make_user, clock):
    alice = make_user("Alice")
    for _ in range(4):
        login(client, alice.email, "wrong-password")

    assert login(client, alice.email, PASSWORD).status_code == 200

    # The count started again: 4 more wrong tries are still only 401
    for _ in range(4):
        assert login(client, alice.email, "wrong-password").status_code == 401


def test_lockout_is_per_account(client, make_user, clock):
    alice, bob = make_user("Alice"), make_user("Bob")
    for _ in range(5):
        login(client, alice.email, "wrong-password")

    assert login(client, bob.email, PASSWORD).status_code == 200  # Bob is not affected


def test_account_lockout_ignores_email_capitals(client, make_user, clock):
    alice = make_user("Alice")
    for _ in range(5):
        login(client, alice.email.upper(), "wrong-password")

    assert login(client, alice.email, PASSWORD).status_code == 429


# ---------- Login: per IP ----------


def test_too_many_failed_logins_from_one_ip(client, db_session, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.LOGIN_FAILURES_PER_IP, "max_events", 3)  # 30 in real life

    # Wrong passwords for DIFFERENT (unknown) accounts, all from the same IP
    for n in range(3):
        assert login(client, f"nobody{n}@example.com", "x").status_code == 401

    assert login(client, "someone-else@example.com", "x").status_code == 429


def test_successful_logins_are_not_counted(client, make_user, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.LOGIN_FAILURES_PER_IP, "max_events", 3)
    alice = make_user("Alice")

    for _ in range(5):
        assert login(client, alice.email, PASSWORD).status_code == 200


# ---------- Change password ----------


def test_change_password_locks_after_5_wrong_current_passwords(make_user, clock):
    alice = make_user("Alice")

    def change(current):
        return alice.client.post(
            "/profile/change-password", json={"current_password": current, "new_password": "Green-Lamp-77"}
        )

    for _ in range(5):
        assert change("wrong-password").status_code == 400

    assert change(PASSWORD).status_code == 429  # even the right one, for now

    clock.advance(901)
    assert change(PASSWORD).status_code == 200


# ---------- Resend verification ----------


def test_resend_once_per_email_every_2_minutes(client, db_session, clock, sent_emails):
    client.post("/signup", json={"name": "Alice", "email": "alice@example.com", "password": PASSWORD})
    sent_emails.clear()

    assert client.post("/resend-verification", json={"email": "alice@example.com"}).status_code == 200
    response = client.post("/resend-verification", json={"email": "Alice@Example.com"})
    assert response.status_code == 429
    assert len(sent_emails) == 1  # the second request sent nothing

    clock.advance(121)
    assert client.post("/resend-verification", json={"email": "alice@example.com"}).status_code == 200
    assert len(sent_emails) == 2


def test_resend_limit_applies_to_unknown_emails_too(client, db_session, clock):
    # The same reply for every email, so the limit reveals nothing about accounts
    assert client.post("/resend-verification", json={"email": "nobody@example.com"}).status_code == 200
    assert client.post("/resend-verification", json={"email": "nobody@example.com"}).status_code == 429


def test_resend_limit_per_ip(client, db_session, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.RESEND_PER_IP, "max_events", 3)  # 10 in real life

    for n in range(3):
        assert client.post("/resend-verification", json={"email": f"x{n}@example.com"}).status_code == 200

    assert client.post("/resend-verification", json={"email": "x9@example.com"}).status_code == 429


# ---------- Forgot / reset password ----------


def test_forgot_password_once_per_email_every_2_minutes(client, make_user, clock, sent_emails):
    make_user("Alice")
    sent_emails.clear()

    assert client.post("/forgot-password", json={"email": "alice@example.com"}).status_code == 200
    response = client.post("/forgot-password", json={"email": "Alice@Example.com"})
    assert response.status_code == 429
    assert len(sent_emails) == 1  # the second request sent nothing

    clock.advance(121)
    assert client.post("/forgot-password", json={"email": "alice@example.com"}).status_code == 200
    assert len(sent_emails) == 2


def test_forgot_password_limit_applies_to_unknown_emails_too(client, db_session, clock):
    # The same reply for every email, so the limit reveals nothing about accounts
    assert client.post("/forgot-password", json={"email": "nobody@example.com"}).status_code == 200
    assert client.post("/forgot-password", json={"email": "nobody@example.com"}).status_code == 429


def test_forgot_password_limit_per_ip(client, db_session, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.FORGOT_PER_IP, "max_events", 3)  # 10 in real life

    for n in range(3):
        assert client.post("/forgot-password", json={"email": f"x{n}@example.com"}).status_code == 200

    assert client.post("/forgot-password", json={"email": "x9@example.com"}).status_code == 429


def test_reset_password_limit_per_ip(client, db_session, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.RESET_PER_IP, "max_events", 3)  # 20 in real life
    body = {"token": "garbage", "new_password": "Green-Lamp-77"}

    for _ in range(3):
        assert client.post("/reset-password", json=body).status_code == 400

    response = client.post("/reset-password", json=body)
    assert response.status_code == 429
    assert "Retry-After" in response.headers

    clock.advance(15 * 60)
    assert client.post("/reset-password", json=body).status_code == 400


# ---------- Sign-up ----------


def test_signup_limit_per_ip(client, db_session, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.SIGNUPS_PER_IP, "max_events", 3)  # 20 in real life

    for n in range(3):
        assert signup(client, n).status_code == 201

    response = signup(client, 99)
    assert response.status_code == 429
    assert "Too many sign-ups" in response.json()["detail"]
    assert db_session.query(User).filter_by(email="user99@example.com").first() is None

    clock.advance(601)  # 10 minutes later
    assert signup(client, 99).status_code == 201


# ---------- RATE_LIMIT_SKIP_LOCALHOST ----------


@pytest.fixture
def local_client(client):
    """A test client whose requests come from 127.0.0.1 (like the browser on this computer)."""
    return TestClient(app, client=("127.0.0.1", 50000))


def test_localhost_is_limited_when_the_setting_is_off(local_client, db_session, clock, monkeypatch):
    monkeypatch.setattr(rate_limit.SIGNUPS_PER_IP, "max_events", 3)

    for n in range(3):
        assert signup(local_client, n).status_code == 201
    assert signup(local_client, 99).status_code == 429


def test_localhost_skips_per_ip_limits_when_the_setting_is_on(local_client, db_session, clock, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_SKIP_LOCALHOST", "true")
    monkeypatch.setattr(rate_limit.SIGNUPS_PER_IP, "max_events", 3)

    for n in range(5):
        assert signup(local_client, n).status_code == 201  # more than the limit


def test_skip_localhost_never_skips_the_account_lockout(local_client, make_user, clock, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_SKIP_LOCALHOST", "true")
    alice = make_user("Alice")

    for _ in range(5):
        login(local_client, alice.email, "wrong-password")

    assert login(local_client, alice.email, PASSWORD).status_code == 429


def test_skip_localhost_does_not_help_other_addresses(client, db_session, clock, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_SKIP_LOCALHOST", "true")
    monkeypatch.setattr(rate_limit.SIGNUPS_PER_IP, "max_events", 3)

    for n in range(3):
        signup(client, n)  # the normal test client is not 127.0.0.1
    assert signup(client, 99).status_code == 429
