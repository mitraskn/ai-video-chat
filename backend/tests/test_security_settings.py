# Security settings: a strong JWT_SECRET is required, and the root .gitignore
# keeps secrets and private data out of git.
from pathlib import Path

import pytest

from app.services import auth as auth_service

PROJECT_ROOT = Path(__file__).resolve().parents[2]  # backend/tests → project root


# ---------- JWT_SECRET ----------


def test_short_jwt_secret_is_refused(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "x" * 31)

    with pytest.raises(RuntimeError, match="too short") as error:
        auth_service.check_jwt_secret()
    # The message says how to make a new one, and never shows the secret itself
    assert "secrets.token_urlsafe" in str(error.value)
    assert "x" * 31 not in str(error.value)


def test_missing_jwt_secret_is_refused(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="JWT_SECRET is not set"):
        auth_service.check_jwt_secret()


def test_long_jwt_secret_is_accepted(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "x" * 32)

    auth_service.check_jwt_secret()  # no error


def test_server_does_not_start_with_a_weak_secret(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("JWT_SECRET", "short")
    # "with TestClient" runs the start-up code (lifespan), which must stop
    with pytest.raises(RuntimeError, match="too short"):
        with TestClient(app):
            pass


# ---------- Root .gitignore ----------


@pytest.mark.parametrize(
    "rule",
    [".env", ".env.*", ".claude/settings.local.json", "backend/uploads/", "backend/samples/", "backend/models/"],
)
def test_root_gitignore_protects_secrets_and_private_data(rule):
    lines = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert rule in lines
