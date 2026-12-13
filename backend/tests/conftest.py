# Shared test setup: every test uses a fresh in-memory SQLite database, never MySQL.
from types import SimpleNamespace

import anyio.from_thread
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db, get_session_factory
from app.main import app
from app.models.user import User
from app.services import calls as calls_service
from app.services import email as email_service
from app.services import rate_limit
from app.services.ai import pipeline, summarize, transcribe

# StaticPool + check_same_thread=False: all sessions share ONE connection,
# so they all see the same in-memory database (otherwise each would get an empty one).
test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture(autouse=True)
def sent_emails(monkeypatch):
    """Replace the real email sender with a fake in EVERY test (autouse=True),
    so tests never send real emails. Each "sent" email is saved in this list."""
    emails = []

    def fake_send_email(to, subject, body):
        emails.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr(email_service, "send_email", fake_send_email)
    # Fixed settings so tests don't depend on what is in backend/.env
    monkeypatch.setenv("BACKEND_URL", "http://backend.test")
    monkeypatch.setenv("FRONTEND_URL", "http://frontend.test")
    monkeypatch.setenv("JWT_SECRET", "test-secret-" + "x" * 40)  # long enough (see auth.py)
    monkeypatch.delenv("RATE_LIMIT_SKIP_LOCALHOST", raising=False)  # tests choose this themselves
    rate_limit.reset_all()  # every test starts with no login/sign-up attempts counted
    return emails


@pytest.fixture
def db_session():
    """A database session for checking data directly in tests."""
    Base.metadata.create_all(bind=test_engine)  # fresh tables for each test
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)  # wipe everything afterwards


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch, tmp_path):
    """Safety net for EVERY test: the real Whisper model and the real Ollama server
    can never be used. Tests that need them replace these with their own fakes."""

    class NoWhisper:
        def __init__(self, *args, **kwargs):
            raise AssertionError("A test tried to load the real Whisper model")

    def no_ollama(*args, **kwargs):
        raise AssertionError("A test tried to call the real Ollama server")

    monkeypatch.setattr("faster_whisper.WhisperModel", NoWhisper)
    monkeypatch.setattr(transcribe, "_model", None)  # no model cached from another test
    monkeypatch.setattr(summarize, "httpx", SimpleNamespace(post=no_ollama))
    # Uploaded audio goes to a temporary folder, never to backend/uploads
    monkeypatch.setattr(calls_service, "UPLOAD_DIR", tmp_path / "call-audio")
    # Debug copies of recordings: off, and never into backend/debug-recordings
    monkeypatch.delenv("KEEP_DEBUG_RECORDINGS", raising=False)
    monkeypatch.setattr(pipeline, "DEBUG_RECORDINGS_DIR", tmp_path / "debug-recordings")


@pytest.fixture
def shared_portal():
    """ONE event loop (in a background thread) for all test clients of a test.

    Normally each TestClient runs the app in its own event loop. Then, when one
    user's WebSocket sends a message to another user's socket, the other loop is
    not woken up and the test hangs. The real server has a single loop, so the
    tests use a single loop too.
    """
    with anyio.from_thread.start_blocking_portal() as portal:
        yield portal


def new_test_client(portal) -> TestClient:
    test_client = TestClient(app)
    test_client.portal = portal  # run on the shared loop (see shared_portal)
    return test_client


@pytest.fixture
def client(db_session, shared_portal):
    """TestClient whose endpoints use the SQLite test database."""

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # The WebSocket route opens its own short sessions: make those use SQLite too
    app.dependency_overrides[get_session_factory] = lambda: TestSessionLocal
    # Not using "with TestClient(...)" on purpose: that would run the startup
    # code, which creates tables in the real MySQL database.
    yield new_test_client(shared_portal)
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(client, db_session, shared_portal):
    """Factory: make_user("Alice") creates a verified user, logs them in, and
    returns an object with .id and .client (their OWN TestClient with their own
    login cookie, so several users can act in one test)."""

    def _make(name: str, verified: bool = True):
        email = f"{name.lower()}@example.com"
        user_client = new_test_client(shared_portal)  # own cookies, shared loop
        user_client.post("/signup", json={"name": name, "email": email, "password": "Blue-Kettle-42"})
        user = db_session.query(User).filter_by(email=email).one()
        user.is_verified = verified
        db_session.commit()
        if verified:
            response = user_client.post("/login", json={"email": email, "password": "Blue-Kettle-42"})
            assert response.status_code == 200
        return SimpleNamespace(id=user.id, name=name, email=email, client=user_client)

    return _make
