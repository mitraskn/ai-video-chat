# One-time script: add the token_version column to an existing "users" table
# (needed for "logout and password change end all old logins", see SECURITY.md).
# Base.metadata.create_all never adds columns to an existing table, so we do it here.
#
# Run from inside backend/:  uv run python -m scripts.add_token_version_column
# Safe to run more than once: if the column already exists, nothing happens.
# Existing users get token_version = 0. Logins made before the new code have no
# version in their token, so everyone has to log in once more (on purpose).
from sqlalchemy import Engine

from scripts.add_profile_columns import add_missing_columns

SECURITY_COLUMNS = ["token_version"]


def add_token_version(engine: Engine) -> list[str]:
    """Add the column if it is missing. Returns the names added."""
    return add_missing_columns(engine, SECURITY_COLUMNS)


if __name__ == "__main__":
    # Imported here so the tests can import add_token_version without
    # touching the real database engine.
    from app.database import engine

    added = add_token_version(engine)
    if added:
        print(f"Added columns to users: {', '.join(added)}")
    else:
        print("Nothing to do: token_version already exists.")
