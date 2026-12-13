from datetime import datetime

from app.models.call import AUDIO, COMPLETED, MISSED, VIDEO
from app.models.user import User
from app.services.calls import save_call, utc_now

ALICE = {"name": "Alice", "email": "alice@example.com", "password": "Blue-Kettle-42"}
BOB = {"name": "Bob", "email": "bob@example.com", "password": "Green-Lamp-77"}


def signup_and_login(client, db_session, person):
    """Create the account, mark it verified, and log in; the client then holds the login cookie."""
    client.post("/signup", json=person)
    user = db_session.query(User).filter_by(email=person["email"]).one()
    user.is_verified = True  # skip the email link; verification has its own tests
    db_session.commit()
    response = client.post("/login", json={"email": person["email"], "password": person["password"]})
    assert response.status_code == 200


# ---------- GET /profile ----------


def test_get_profile_logged_in(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.get("/profile")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Alice"
    assert body["email"] == "alice@example.com"
    assert "password" not in body and "password_hash" not in body


def test_get_profile_not_logged_in(client, db_session):
    response = client.get("/profile")

    assert response.status_code == 401


def test_get_profile_after_logout(client, db_session):
    signup_and_login(client, db_session, ALICE)
    client.post("/logout")

    assert client.get("/profile").status_code == 401


# ---------- PUT /profile ----------


def test_update_name(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"name": "Alice Smith"})

    assert response.status_code == 200
    assert response.json()["name"] == "Alice Smith"
    # Really saved in the database
    assert db_session.query(User).filter_by(email="alice@example.com").one().name == "Alice Smith"
    # And shown on the next GET
    assert client.get("/profile").json()["name"] == "Alice Smith"


def test_update_name_trims_spaces(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"name": "  Alice Smith  "})

    assert response.status_code == 200
    assert response.json()["name"] == "Alice Smith"


def test_update_profile_not_logged_in(client, db_session):
    response = client.put("/profile", json={"name": "Hacker"})

    assert response.status_code == 401


def test_update_empty_name_rejected(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"name": ""})

    assert response.status_code == 422


def test_update_spaces_only_name_rejected(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"name": "   "})

    assert response.status_code == 422


def test_update_name_too_long_rejected(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"name": "a" * 101})

    assert response.status_code == 422


def test_update_cannot_change_email(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"name": "Alice", "email": "evil@example.com"})

    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"
    assert db_session.query(User).filter_by(email="evil@example.com").first() is None


# ---------- Own profile only ----------


def test_user_sees_only_own_profile(client, db_session):
    signup_and_login(client, db_session, ALICE)
    client.post("/logout")
    signup_and_login(client, db_session, BOB)

    body = client.get("/profile").json()

    assert body["name"] == "Bob"
    assert body["email"] == "bob@example.com"


def test_user_changes_only_own_profile(client, db_session):
    signup_and_login(client, db_session, ALICE)
    client.post("/logout")
    signup_and_login(client, db_session, BOB)

    client.put("/profile", json={"name": "Bobby"})

    assert db_session.query(User).filter_by(email="bob@example.com").one().name == "Bobby"
    # Alice is untouched
    assert db_session.query(User).filter_by(email="alice@example.com").one().name == "Alice"


# ---------- GET /profile: extra fields and counts ----------


def add_call(db_session, caller_id, callee_id, status=COMPLETED, call_type=VIDEO):
    """Save a finished call straight into the test database."""
    now = utc_now()
    save_call(
        db_session,
        caller_id=caller_id,
        callee_id=callee_id,
        call_type=call_type,
        status=status,
        started_at=now,
        answered_at=now if status == COMPLETED else None,
        ended_at=now,
    )


def test_get_profile_extra_fields(make_user):
    alice = make_user("Alice")

    body = alice.client.get("/profile").json()

    assert body["is_verified"] is True
    assert body["bio"] is None and body["city"] is None
    datetime.fromisoformat(body["created_at"])  # a real date-time string
    assert body["friends_count"] == 0
    assert body["video_calls_count"] == 0
    assert body["audio_calls_count"] == 0


def test_friends_count_only_accepted(make_user):
    alice, bob, carol, dave = make_user("Alice"), make_user("Bob"), make_user("Carol"), make_user("Dave")
    # Bob accepts Alice's request (Alice is the SENDER)
    request_id = alice.client.post("/friend-requests", json={"receiver_id": bob.id}).json()["id"]
    bob.client.post(f"/friend-requests/{request_id}/accept")
    # Alice accepts Carol's request (Alice is the RECEIVER)
    request_id = carol.client.post("/friend-requests", json={"receiver_id": alice.id}).json()["id"]
    alice.client.post(f"/friend-requests/{request_id}/accept")
    # Dave's request is rejected: does not count
    request_id = dave.client.post("/friend-requests", json={"receiver_id": alice.id}).json()["id"]
    alice.client.post(f"/friend-requests/{request_id}/reject")

    assert alice.client.get("/profile").json()["friends_count"] == 2
    assert bob.client.get("/profile").json()["friends_count"] == 1
    assert dave.client.get("/profile").json()["friends_count"] == 0


def test_friends_count_ignores_pending(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    alice.client.post("/friend-requests", json={"receiver_id": bob.id})

    assert alice.client.get("/profile").json()["friends_count"] == 0


def counts(user):
    """(video calls, audio calls) from the user's own profile."""
    body = user.client.get("/profile").json()
    return body["video_calls_count"], body["audio_calls_count"]


def test_video_and_audio_calls_counted_separately(make_user, db_session):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    add_call(db_session, alice.id, bob.id)  # Alice called (video)
    add_call(db_session, bob.id, alice.id, status=MISSED)  # Alice was called (missed still counts)
    add_call(db_session, alice.id, bob.id, call_type=AUDIO)  # Alice called (audio)
    add_call(db_session, bob.id, alice.id, status=MISSED, call_type=AUDIO)  # missed audio counts too
    add_call(db_session, bob.id, carol.id, call_type=AUDIO)  # not Alice's call

    assert counts(alice) == (2, 2)
    assert counts(bob) == (2, 3)
    assert counts(carol) == (0, 1)


# ---------- PUT /profile: bio and city ----------


def test_update_bio_and_city(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"bio": "  Hello there  ", "city": "Chennai"})

    assert response.status_code == 200
    body = response.json()
    assert body["bio"] == "Hello there"  # spaces trimmed
    assert body["city"] == "Chennai"
    assert body["name"] == "Alice"  # not sent, so unchanged
    assert "friends_count" in body  # PUT returns the full profile too
    user = db_session.query(User).filter_by(email="alice@example.com").one()
    db_session.refresh(user)  # reload: the change was saved by another session
    assert user.bio == "Hello there" and user.city == "Chennai"


def test_partial_update_keeps_other_fields(client, db_session):
    signup_and_login(client, db_session, ALICE)
    client.put("/profile", json={"bio": "My bio", "city": "Chennai"})

    body = client.put("/profile", json={"city": "Delhi"}).json()

    assert body["bio"] == "My bio"
    assert body["city"] == "Delhi"


def test_empty_bio_clears_it(client, db_session):
    signup_and_login(client, db_session, ALICE)
    client.put("/profile", json={"bio": "My bio", "city": "Chennai"})

    body = client.put("/profile", json={"bio": "", "city": None}).json()

    assert body["bio"] is None
    assert body["city"] is None


def test_bio_and_city_max_length_allowed(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = client.put("/profile", json={"bio": "a" * 160, "city": "b" * 60})

    assert response.status_code == 200


def test_bio_too_long_rejected(client, db_session):
    signup_and_login(client, db_session, ALICE)

    assert client.put("/profile", json={"bio": "a" * 161}).status_code == 422


def test_city_too_long_rejected(client, db_session):
    signup_and_login(client, db_session, ALICE)

    assert client.put("/profile", json={"city": "a" * 61}).status_code == 422


def test_null_name_rejected(client, db_session):
    signup_and_login(client, db_session, ALICE)

    assert client.put("/profile", json={"name": None}).status_code == 422


# ---------- POST /profile/change-password ----------


def change_password(client, current, new):
    return client.post("/profile/change-password", json={"current_password": current, "new_password": new})


def test_change_password_success(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = change_password(client, "Blue-Kettle-42", "Quiet-River-19")

    assert response.status_code == 200
    # Still logged in with the same cookie
    assert client.get("/profile").status_code == 200
    # New password works, old one doesn't
    login = {"email": ALICE["email"]}
    assert client.post("/login", json={**login, "password": "Quiet-River-19"}).status_code == 200
    assert client.post("/login", json={**login, "password": "Blue-Kettle-42"}).status_code == 401
    # Stored as a hash, never as the plain password
    user = db_session.query(User).filter_by(email=ALICE["email"]).one()
    db_session.refresh(user)
    assert user.password_hash != "Quiet-River-19"


def test_change_password_wrong_current(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = change_password(client, "wrongpass", "Quiet-River-19")

    assert response.status_code == 400
    assert response.json()["detail"] == "Current password is incorrect"
    # Old password still works
    assert client.post("/login", json={"email": ALICE["email"], "password": "Blue-Kettle-42"}).status_code == 200


def test_change_password_same_as_current(client, db_session):
    signup_and_login(client, db_session, ALICE)

    response = change_password(client, "Blue-Kettle-42", "Blue-Kettle-42")

    assert response.status_code == 400
    assert "different" in response.json()["detail"]


def test_change_password_too_short(client, db_session):
    signup_and_login(client, db_session, ALICE)

    assert change_password(client, "Blue-Kettle-42", "short").status_code == 422


def test_change_password_too_long(client, db_session):
    signup_and_login(client, db_session, ALICE)

    # 25 emoji x 4 bytes = 100 bytes, over bcrypt's 72-byte limit
    assert change_password(client, "Blue-Kettle-42", "😀" * 25).status_code == 422


def test_change_password_not_logged_in(client, db_session):
    assert change_password(client, "Blue-Kettle-42", "Quiet-River-19").status_code == 401


def test_change_password_only_own_account(client, db_session):
    signup_and_login(client, db_session, ALICE)
    client.post("/logout")
    signup_and_login(client, db_session, BOB)

    change_password(client, "Green-Lamp-77", "Tall-Window-55")

    # Alice's password is untouched
    assert client.post("/login", json={"email": ALICE["email"], "password": "Blue-Kettle-42"}).status_code == 200
