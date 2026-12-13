import importlib

import dotenv
import pytest
from sqlalchemy.orm import Session

import app.database as database

# These tests do NOT need a running MySQL server:
# creating an engine or a session does not open a connection until a query runs.


class FakeSession:
    """Stand-in for a real session that remembers whether close() was called."""

    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_get_db_yields_a_session():
    gen = database.get_db()
    db = next(gen)

    assert isinstance(db, Session)
    gen.close()  # finish the generator so the session is closed


def test_get_db_closes_session_after_use(monkeypatch):
    fake = FakeSession()
    # Make get_db() use our fake session instead of a real one.
    monkeypatch.setattr(database, "SessionLocal", lambda: fake)

    gen = database.get_db()
    assert next(gen) is fake
    assert fake.closed is False

    gen.close()  # like FastAPI finishing the request
    assert fake.closed is True


def test_get_db_closes_session_even_on_error(monkeypatch):
    fake = FakeSession()
    monkeypatch.setattr(database, "SessionLocal", lambda: fake)

    gen = database.get_db()
    next(gen)
    # Simulate an error inside the endpoint; the finally block must still close.
    try:
        gen.throw(ValueError("endpoint failed"))
    except ValueError:
        pass

    assert fake.closed is True


def test_base_has_users_table():
    # Importing app.models registers the User model on Base.
    import app.models  # noqa: F401

    assert "users" in database.Base.metadata.tables
