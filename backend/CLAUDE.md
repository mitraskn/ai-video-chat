# Backend Rules (FastAPI)

## Stack
- Python with FastAPI (REST API + WebSocket), run by Uvicorn
- MySQL with SQLAlchemy
- Pydantic for request/response data
- pytest + pytest-cov for tests
- uv for packages and virtual environment (.venv)

## Folder structure
- app/main.py → creates the FastAPI app and includes all routers
- app/database.py → MySQL connection (SQLAlchemy)
- app/routers/ → API endpoints, one file per feature (auth.py, friends.py)
- app/models/ → SQLAlchemy classes = MySQL tables (user.py)
- app/schemas/ → Pydantic classes = shape of request/response data
- app/services/ → logic (hashing passwords, sending mail, AI summary)
- tests/ → pytest tests (test_auth.py)

## Rules
- Request flow: router → schema → service → model. Keep logic out of routers.
- Always use SQLAlchemy; never write raw SQL.
- Never store plain passwords; always hash them.
- DB password, SMTP settings and other secrets come from backend/.env.
- Every endpoint must have pytest tests using FastAPI's TestClient.

## Commands (run inside backend/)
- Add a package: uv add <package>
- Run server: uv run uvicorn app.main:app --reload → http://localhost:8000
- API docs: http://localhost:8000/docs
- Run tests: uv run pytest --cov
