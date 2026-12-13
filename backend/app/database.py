import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Load backend/.env no matter which folder the app is started from.
# __file__ is backend/app/database.py, so parent.parent is backend/.
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    # Fail early with a clear message (never print the URL: it contains the password).
    raise RuntimeError("DATABASE_URL is not set in backend/.env")

# The engine manages the connection pool to MySQL.
# pool_pre_ping checks a connection is still alive before using it,
# which avoids "MySQL server has gone away" errors after idle time.
# Creating the engine does NOT connect yet; it connects on first use.
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# SessionLocal() creates a new database session (one per request).
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    """Parent class for all table models in app/models/."""


def get_session_factory():
    """Give the session MAKER to an endpoint (used by the WebSocket route).

    A WebSocket stays open for minutes, so it opens a short session for each
    check instead of holding one session the whole time (a long-open session
    would keep seeing old data, e.g. miss a friendship accepted meanwhile).
    Tests replace this with the SQLite test session maker.
    """
    return SessionLocal


def get_db():
    """Give a database session to an endpoint, then always close it.

    Used in routers like: def endpoint(db: Session = Depends(get_db))
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        # Runs after the request finishes, even if an error happened.
        db.close()
