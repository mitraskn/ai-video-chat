# Rules for NEW passwords (sign-up and change password): at least 10 characters,
# not a very common password, and not containing your email name.
import pytest

from app.models.user import User
from app.services import passwords

GOOD = "Blue-Kettle-42"


def signup(client, password, email="alice@example.com"):
    return client.post("/signup", json={"name": "Alice", "email": email, "password": password})


def error_text(response) -> str:
    return " ".join(err["msg"] for err in response.json()["detail"])


# ---------- Sign-up ----------


def test_good_password_is_accepted(client, db_session):
    assert signup(client, GOOD).status_code == 201


def test_ten_characters_is_enough(client, db_session):
    assert signup(client, "Kq8!vz2#Lm").status_code == 201  # exactly 10


def test_nine_characters_is_too_short(client, db_session):
    response = signup(client, "Kq8!vz2#L")

    assert response.status_code == 422
    assert "at least 10 characters" in error_text(response)


@pytest.mark.parametrize("common", ["password123", "qwertyuiop", "1234567890", "Password123", "ILOVEYOU123"])
def test_common_password_is_refused(client, db_session, common):
    response = signup(client, common)

    assert response.status_code == 422
    assert "too common" in error_text(response)
    assert db_session.query(User).count() == 0


def test_password_with_email_name_is_refused(client, db_session):
    response = signup(client, "Mitra.k-2026!", email="mitra.k@example.com")

    assert response.status_code == 422
    assert "must not contain your email name" in error_text(response)


def test_short_email_name_is_not_checked(client, db_session):
    # "al@..." is too short to be a meaningful part of a password
    assert signup(client, "al-Kettle-42!", email="al@example.com").status_code == 201


# ---------- Change password ----------


def test_change_password_uses_the_same_rules(client, make_user):
    alice = make_user("Alice")  # alice@example.com

    def change(new):
        return alice.client.post(
            "/profile/change-password", json={"current_password": GOOD, "new_password": new}
        )

    assert change("short").status_code == 422
    assert change("qwertyuiop123").status_code == 422  # common
    response = change("Alice-Kettle-99")  # contains "alice"
    assert response.status_code == 400
    assert response.json()["detail"] == "Password must not contain your email name"
    assert change("Green-Lamp-77").status_code == 200


# ---------- Login has no rules (older accounts still work) ----------


def test_old_short_password_can_still_log_in(client, db_session):
    from app.services.user import hash_password

    # An account made before the new rules, with an 8-character password
    db_session.add(
        User(name="Old", email="old@example.com", password_hash=hash_password("abc12345"), is_verified=True)
    )
    db_session.commit()

    response = client.post("/login", json={"email": "old@example.com", "password": "abc12345"})

    assert response.status_code == 200


# ---------- The helper functions ----------


def test_common_list_is_loaded():
    assert passwords.is_common("password123")
    assert passwords.is_common("PASSWORD123")  # capitals ignored
    assert not passwords.is_common(GOOD)


def test_contains_email_name():
    assert passwords.contains_email_name("xxBOBBYxx", "bobby@example.com")
    assert not passwords.contains_email_name("xxbobxx", "bob@example.com")  # name under 4 chars
