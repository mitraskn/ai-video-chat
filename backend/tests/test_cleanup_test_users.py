# Tests for scripts/cleanup_test_users.py, on the SQLite TEST database (never MySQL).
from datetime import datetime

import pytest

from app.models.call import COMPLETED, VIDEO, Call
from app.models.call_summary import DONE, CallSummary
from app.models.friend_request import ACCEPTED, PENDING, FriendRequest
from app.models.user import User
from app.services import calls as calls_service
from scripts import cleanup_test_users

NOW = datetime(2026, 11, 20, 10, 0, 0)


@pytest.fixture
def session_factory(client):
    # client: sets up the test database for the app; this is its session maker
    from app.database import get_session_factory
    from app.main import app

    return app.dependency_overrides[get_session_factory]()


def add_user(db, email):
    user = User(name=email.split("@")[0], email=email, password_hash="x", is_verified=True)
    db.add(user)
    db.commit()
    return user


def add_call(db, caller, callee, with_summary=False):
    call = Call(
        caller_id=caller.id,
        callee_id=callee.id,
        call_type=VIDEO,
        status=COMPLETED,
        started_at=NOW,
        ended_at=NOW,
        duration_seconds=60,
    )
    db.add(call)
    db.commit()
    if with_summary:
        db.add(CallSummary(call_id=call.id, status=DONE, summary="- Something"))
        db.commit()
    return call


@pytest.fixture
def mixed_data(db_session):
    """Two test users, a real user, lookalike emails, and links between them all."""
    db = db_session
    t1 = add_user(db, "e2e-1795-1@example.com")
    t2 = add_user(db, "e2e-probe-1795-2@example.com")
    alice = add_user(db, "alice@example.com")
    bob = add_user(db, "bob@example.com")
    # Lookalikes that must NOT be deleted
    for email in ["e2e-x@gmail.com", "my-e2e-test@example.com", "alice-e2e-@example.com"]:
        add_user(db, email)

    db.add_all(
        [
            FriendRequest(sender_id=t1.id, receiver_id=t2.id, status=ACCEPTED),  # test ↔ test
            FriendRequest(sender_id=alice.id, receiver_id=t1.id, status=PENDING),  # real → test
            FriendRequest(sender_id=alice.id, receiver_id=bob.id, status=ACCEPTED),  # real ↔ real: keep
        ]
    )
    db.commit()
    test_call = add_call(db, t1, t2, with_summary=True)
    mixed_call = add_call(db, alice, t2, with_summary=True)  # real user called a test user
    real_call = add_call(db, alice, bob, with_summary=True)  # keep
    return {"test_call": test_call.id, "mixed_call": mixed_call.id, "real_call": real_call.id}


def counts(db):
    db.expire_all()
    return (
        db.query(User).count(),
        db.query(FriendRequest).count(),
        db.query(Call).count(),
        db.query(CallSummary).count(),
    )


def test_dry_run_reports_and_deletes_nothing(mixed_data, db_session, session_factory, capsys):
    before = counts(db_session)

    assert cleanup_test_users.main([], session_factory) == 0

    output = capsys.readouterr().out
    assert "Would delete:" in output
    assert "test users       2" in output
    assert "friend requests  2" in output
    assert "calls            2" in output
    assert "AI summaries     2" in output
    assert "Dry run: nothing was deleted" in output
    assert counts(db_session) == before


def test_yes_deletes_test_users_and_everything_linked(mixed_data, db_session, session_factory, capsys):
    assert cleanup_test_users.main(["--yes"], session_factory) == 0

    assert "Deleted:" in capsys.readouterr().out
    db_session.expire_all()
    emails = {u.email for u in db_session.query(User)}
    # Only the test users are gone; real users and lookalikes stay
    assert emails == {
        "alice@example.com",
        "bob@example.com",
        "e2e-x@gmail.com",
        "my-e2e-test@example.com",
        "alice-e2e-@example.com",
    }
    # The call between two real users (and its summary) stays; the others are gone
    assert [c.id for c in db_session.query(Call)] == [mixed_data["real_call"]]
    assert [s.call_id for s in db_session.query(CallSummary)] == [mixed_data["real_call"]]
    # Only the real ↔ real friend request is left
    assert db_session.query(FriendRequest).count() == 1


def test_leftover_recording_files_are_deleted(mixed_data, db_session, session_factory):
    calls_service.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)  # a temporary folder in tests
    test_file = calls_service.UPLOAD_DIR / f"call-{mixed_data['test_call']}.webm"
    real_file = calls_service.UPLOAD_DIR / f"call-{mixed_data['real_call']}.webm"
    test_file.write_bytes(b"audio")
    real_file.write_bytes(b"audio")

    cleanup_test_users.main(["--yes"], session_factory)

    assert not test_file.exists()
    assert real_file.exists()  # a real user's call: untouched


def test_dry_run_keeps_files(mixed_data, session_factory):
    calls_service.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    test_file = calls_service.UPLOAD_DIR / f"call-{mixed_data['test_call']}.webm"
    test_file.write_bytes(b"audio")

    cleanup_test_users.main([], session_factory)

    assert test_file.exists()


def test_second_run_finds_nothing(mixed_data, session_factory, capsys):
    cleanup_test_users.main(["--yes"], session_factory)
    capsys.readouterr()

    cleanup_test_users.main(["--yes"], session_factory)

    assert "Nothing to do" in capsys.readouterr().out


def test_failure_deletes_nothing(mixed_data, db_session, session_factory):
    before = counts(db_session)

    def broken_session_factory():
        # A session where all the deletes run, but saving them at the end fails
        db = session_factory()

        def broken_commit():
            raise RuntimeError("database went away")

        db.commit = broken_commit
        return db

    with pytest.raises(RuntimeError):
        cleanup_test_users.main(["--yes"], broken_session_factory)

    assert counts(db_session) == before  # the deletes were undone: nothing is gone
