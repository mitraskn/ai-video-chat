from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException

from app.models.user import User
from app.services import auth as auth_service

SIGNUP = {"name": "Alice", "email": "alice@example.com", "password": "Blue-Kettle-42"}
LOGIN = {"email": "alice@example.com", "password": "Blue-Kettle-42"}


@pytest.fixture
def user(client, db_session):
    """Create Alice through the real sign-up endpoint, mark her verified, return her DB row."""
    client.post("/signup", json=SIGNUP)
    alice = db_session.query(User).filter_by(email="alice@example.com").one()
    alice.is_verified = True
    db_session.commit()
    return alice


# ---------- POST /login ----------


def test_login_success_sets_cookie(client, user):
    response = client.post("/login", json=LOGIN)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == user.id
    assert body["email"] == "alice@example.com"
    assert "password" not in body and "password_hash" not in body

    # The cookie must be httpOnly so JavaScript can't read it
    set_cookie = response.headers["set-cookie"].lower()
    assert set_cookie.startswith("access_token=")
    assert "httponly" in set_cookie

    # The cookie holds a JWT for this user
    token = response.cookies["access_token"]
    payload = jwt.decode(token, auth_service._get_secret(), algorithms=["HS256"])
    assert payload["sub"] == str(user.id)


def test_login_token_expires_in_one_day(client, user):
    response = client.post("/login", json=LOGIN)

    token = response.cookies["access_token"]
    payload = jwt.decode(token, auth_service._get_secret(), algorithms=["HS256"])
    expires = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    expected = datetime.now(timezone.utc) + timedelta(days=1)
    assert abs((expires - expected).total_seconds()) < 60


def test_login_wrong_password(client, user):
    response = client.post("/login", json={**LOGIN, "password": "wrong-password"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}
    assert "access_token" not in response.cookies


def test_login_short_wrong_password_is_401_not_422(client, user):
    response = client.post("/login", json={**LOGIN, "password": "x"})

    assert response.status_code == 401


def test_login_unknown_email(client, user):
    response = client.post("/login", json={**LOGIN, "email": "nobody@example.com"})

    assert response.status_code == 401
    # Same message as wrong password: don't reveal which emails exist
    assert response.json() == {"detail": "Invalid email or password"}


def test_login_uppercase_email(client, user):
    response = client.post("/login", json={**LOGIN, "email": "ALICE@Example.COM"})

    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"


def test_login_unverified_user_gets_403(client):
    client.post("/signup", json=SIGNUP)  # signed up, but never verified

    response = client.post("/login", json=LOGIN)

    assert response.status_code == 403
    assert response.json() == {"detail": "Please verify your email first"}
    assert "access_token" not in response.cookies


def test_login_unverified_wrong_password_still_401(client):
    # Strangers must not learn that the account exists but is unverified
    client.post("/signup", json=SIGNUP)

    response = client.post("/login", json={**LOGIN, "password": "wrong-password"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}


# ---------- POST /logout ----------


def test_logout_removes_cookie(client, user):
    client.post("/login", json=LOGIN)
    assert "access_token" in client.cookies

    response = client.post("/logout")

    assert response.status_code == 200
    # The server tells the browser to delete the cookie (expire it now)
    set_cookie = response.headers["set-cookie"].lower()
    assert set_cookie.startswith("access_token=")
    assert "max-age=0" in set_cookie
    # And the test client really no longer has it
    assert "access_token" not in client.cookies


# ---------- get_current_user ----------


def test_get_current_user_valid_token(user, db_session):
    token = auth_service.create_access_token(user.id, user.token_version)

    current = auth_service.get_current_user(access_token=token, db=db_session)

    assert current.id == user.id


def test_get_current_user_missing_token(db_session):
    with pytest.raises(HTTPException) as error:
        auth_service.get_current_user(access_token=None, db=db_session)
    assert error.value.status_code == 401


def test_get_current_user_fake_token(db_session):
    with pytest.raises(HTTPException) as error:
        auth_service.get_current_user(access_token="not-a-real-jwt", db=db_session)
    assert error.value.status_code == 401


def test_get_current_user_wrong_secret(user, db_session):
    # Looks like a real token, but was signed by someone without our secret
    forged = jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(days=1)},
        "attacker-secret",
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as error:
        auth_service.get_current_user(access_token=forged, db=db_session)
    assert error.value.status_code == 401


def test_get_current_user_expired_token(user, db_session):
    expired = jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
        auth_service._get_secret(),
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as error:
        auth_service.get_current_user(access_token=expired, db=db_session)
    assert error.value.status_code == 401


def test_get_current_user_rejects_verify_token(user, db_session):
    # The link in the verification email must NOT work as a login cookie
    verify_token = auth_service.create_verification_token(user.id)
    with pytest.raises(HTTPException) as error:
        auth_service.get_current_user(access_token=verify_token, db=db_session)
    assert error.value.status_code == 401


def test_get_current_user_deleted_user(db_session):
    # Valid signature, but no user with this id exists
    token = auth_service.create_access_token(9999, 0)
    with pytest.raises(HTTPException) as error:
        auth_service.get_current_user(access_token=token, db=db_session)
    assert error.value.status_code == 401


def test_missing_jwt_secret_gives_clear_error(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        auth_service.create_access_token(1, 0)
