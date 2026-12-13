# Tests for the one-time script scripts/add_profile_columns.py.
# Uses its OWN throwaway in-memory SQLite database, never MySQL.
from sqlalchemy import create_engine, inspect, text

from scripts.add_profile_columns import add_missing_columns


def make_old_users_table():
    """A database whose users table was created BEFORE bio and city existed."""
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        # Test setup only: build an old-style table for the script to upgrade.
        conn.execute(
            text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL, "
                "email VARCHAR(255) NOT NULL, password_hash VARCHAR(255) NOT NULL, "
                "is_verified BOOLEAN NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text("INSERT INTO users VALUES (1, 'Test', 'test@example.com', 'hash', 1, '2026-01-01 00:00:00')")
        )
    return engine


def column_names(engine):
    return {col["name"] for col in inspect(engine).get_columns("users")}


def test_adds_missing_columns():
    engine = make_old_users_table()

    added = add_missing_columns(engine)

    assert added == ["bio", "city"]
    assert {"bio", "city"} <= column_names(engine)
    # The existing row is kept, with empty (NULL) bio and city
    with engine.connect() as conn:
        row = conn.execute(text("SELECT name, bio, city FROM users")).one()
    assert tuple(row) == ("Test", None, None)


def test_running_twice_does_nothing():
    engine = make_old_users_table()
    add_missing_columns(engine)

    assert add_missing_columns(engine) == []


# ---------- scripts/add_token_version_column.py ----------


def test_adds_token_version_with_zero_for_existing_users():
    from scripts.add_token_version_column import add_token_version

    engine = make_old_users_table()

    assert add_token_version(engine) == ["token_version"]
    with engine.connect() as conn:
        version = conn.execute(text("SELECT token_version FROM users WHERE id = 1")).scalar_one()
    assert version == 0  # existing users start at version 0
    assert add_token_version(engine) == []  # second run: nothing to do
