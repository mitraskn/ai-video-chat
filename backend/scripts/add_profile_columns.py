# One-time script: add the profile columns (bio, city, created_at) to an
# existing "users" table. Base.metadata.create_all only creates MISSING TABLES;
# it never adds columns to a table that already exists, so we do it here.
#
# Run from inside backend/:  uv run python -m scripts.add_profile_columns
# Safe to run more than once: columns that already exist are skipped.
from sqlalchemy import Engine, inspect, text
from sqlalchemy.schema import CreateColumn

from app.models.user import User

# The columns this script may add (they must exist on the User model).
PROFILE_COLUMNS = ["bio", "city", "created_at"]


def add_missing_columns(engine: Engine, columns: list[str] = PROFILE_COLUMNS) -> list[str]:
    """Add any of these columns missing from the users table. Returns the names added.
    (Also used by add_token_version_column.py with its own column list.)"""
    table = User.__table__
    existing = {col["name"] for col in inspect(engine).get_columns(table.name)}
    missing = [name for name in columns if name not in existing]

    # engine.begin() opens a transaction and commits it at the end of the block.
    with engine.begin() as conn:
        for name in missing:
            # CreateColumn turns the model's column into the right SQL for this
            # database, e.g. "bio VARCHAR(160)", so the type is never typed by hand.
            column_sql = CreateColumn(table.columns[name]).compile(dialect=engine.dialect)
            # SQLAlchemy has no "add column" command (that needs a migration tool
            # like Alembic), so only this ALTER TABLE line is written as text.
            # The names come from our own code, never from user input.
            conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {column_sql}"))
    return missing


if __name__ == "__main__":
    # Imported here so the tests can import add_missing_columns without
    # touching the real database engine.
    from app.database import engine

    added = add_missing_columns(engine)
    if added:
        print(f"Added columns to users: {', '.join(added)}")
    else:
        print("Nothing to do: all profile columns already exist.")
