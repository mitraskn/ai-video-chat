import bcrypt

from app.models.user import User

VALID = {"name": "Alice", "email": "alice@example.com", "password": "Blue-Kettle-42"}


def test_signup_success(client):
    response = client.post("/signup", json=VALID)

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Alice"
    assert body["email"] == "alice@example.com"
    assert body["is_verified"] is False
    assert isinstance(body["id"], int)
    # The password (or its hash) must never be sent back
    assert "password" not in body
    assert "password_hash" not in body


def test_signup_saves_hashed_password(client, db_session):
    client.post("/signup", json=VALID)

    user = db_session.query(User).filter_by(email="alice@example.com").one()
    assert user.password_hash != "Blue-Kettle-42"
    assert user.password_hash.startswith("$2")  # bcrypt hashes start with $2b$
    assert bcrypt.checkpw(b"Blue-Kettle-42", user.password_hash.encode())
    assert user.created_at is not None


def test_signup_duplicate_email(client):
    client.post("/signup", json=VALID)
    response = client.post("/signup", json=VALID)

    assert response.status_code == 400
    assert response.json() == {"detail": "Email already registered"}


def test_signup_email_is_lowercased(client, db_session):
    response = client.post("/signup", json={**VALID, "email": "Alice@Example.COM"})

    assert response.status_code == 201
    assert response.json()["email"] == "alice@example.com"
    assert db_session.query(User).one().email == "alice@example.com"


def test_signup_duplicate_email_different_case(client):
    client.post("/signup", json=VALID)
    response = client.post("/signup", json={**VALID, "email": "ALICE@example.com"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Email already registered"}


def test_signup_missing_password(client):
    response = client.post("/signup", json={"name": "Alice", "email": "alice@example.com"})

    assert response.status_code == 422


def test_signup_invalid_email(client):
    response = client.post("/signup", json={**VALID, "email": "not-an-email"})

    assert response.status_code == 422


def test_signup_password_too_short(client):
    response = client.post("/signup", json={**VALID, "password": "short"})

    assert response.status_code == 422


def test_signup_password_too_long_for_bcrypt(client):
    response = client.post("/signup", json={**VALID, "password": "a" * 73})

    assert response.status_code == 422


def test_signup_empty_name(client):
    response = client.post("/signup", json={**VALID, "name": ""})

    assert response.status_code == 422


def test_signup_spaces_only_name(client):
    response = client.post("/signup", json={**VALID, "name": "   "})

    assert response.status_code == 422


def test_signup_name_is_trimmed(client):
    response = client.post("/signup", json={**VALID, "name": "  Alice  "})

    assert response.status_code == 201
    assert response.json()["name"] == "Alice"
