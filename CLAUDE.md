# AI Video & Audio Chat App

## Project overview
A web app where users sign up, verify their email, add friends,
make one-to-one video/audio calls, and get an AI summary of each call.

## Tech stack
- Frontend: Next.js (React), Tailwind CSS, WebRTC
- API: FastAPI (REST API + WebSocket)
- Backend: Python, SMTP + Mailpit, Whisper, Ollama
- Database: MySQL with SQLAlchemy
- Testing: pytest + pytest-cov (backend), Playwright (frontend)
- Tools: uv (Python), npm (JavaScript), Uvicorn (backend server)

## Folder structure
- frontend/ → Next.js app. Rules: see frontend/CLAUDE.md
- backend/  → FastAPI app. Rules: see backend/CLAUDE.md
- docs/SRS.md → requirements (SRS)
- mermaid/diagrams.md → workflow diagrams (PNG copies in mermaid/images/)
- user-guide/USER-GUIDE.md → how to use the app, for normal users (screenshots in user-guide/images/)
- SECURITY.md → security measures and the before-deployment checklist

## How to run
- Frontend: cd frontend && npm run dev → http://localhost:3000
- Backend: cd backend && uv run uvicorn app.main:app --reload → http://localhost:8000
- Backend tests: cd backend && uv run pytest --cov
- Frontend tests: stop `npm run dev`, then cd frontend && npm run e2e:serve (production build on :3000),
  and in another terminal: cd frontend && npm run test:e2e
- AI summary test (slow, needs Ollama + Whisper; on request only): cd frontend && npm run test:summary
- User guide screenshots (on request): with the production build running, cd frontend && npm run docs:screenshots
  → user-guide/images/ (makes fake e2e users; remove them with backend/scripts/cleanup_test_users.py)
- Mailpit inbox: http://localhost:8025

## Workflow rules
- Work on ONE task at a time.
- Before writing code, explain your plan and wait for my approval.
- Only change files needed for the current task.
- Every feature must have tests; run them before saying a task is done.
- After finishing, list the files you changed and what each change does.

## General rules
- Secrets (passwords, keys) go only in .env files; never hard-code them.
- Never commit or print .env files.
- Use uv for Python packages (never pip) and npm for JavaScript packages.
- Keep code simple; I am learning, so add short comments for non-obvious code.
