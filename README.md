# AI Video & Audio Chat

## Overview
A web app where users sign up, add friends and make one-to-one video or audio calls.
After each call, the app writes an AI summary of what was said.
The AI runs on the local computer, so call audio is never sent to an outside service.

---

## How It Works
- **Sign up and verify:** create an account and confirm it through a link sent by email
- **Add friends:** search for other users, send friend requests and accept them
- **Call:** start a one-to-one video or audio call with a friend (WebRTC)
- **AI summary:** after the call, Whisper turns the recording into text and Ollama writes the summary, all on the local computer

---

## Features

| Feature | Description |
|---------|-------------|
| Accounts | Sign up, login and a profile page |
| Email verification | Users confirm their email before the first login |
| Forgot password | One-time reset link by email, valid for 30 minutes |
| Friends | Search users, send requests, accept them |
| Video and audio calls | One-to-one calls with mute, camera off and a call timer |
| Call history | Separate counts for video and audio calls |
| AI call summary | Transcript with Whisper, summary with Ollama |
| Themes | Light (black and white) and dark (navy) themes with a switch |

---

## Test Results

| Tests | Tool | Result |
|-------|------|--------|
| Backend | pytest + pytest-cov | 320 passed, **97%** coverage |
| Frontend end-to-end | Playwright | 41 passed (11 test files) |

> The slow AI summary test (Whisper + Ollama) runs separately and is not counted above.

---

## Tools and Libraries Used

| | |
|--|--|
| Frontend | Next.js (React), Tailwind CSS, WebRTC, lucide icons |
| Backend | Python, FastAPI (REST API + WebSocket), Uvicorn |
| Database | MySQL with SQLAlchemy |
| AI | [faster-whisper](https://huggingface.co/Systran/faster-whisper-base) (speech to text), [Ollama](https://ollama.com/) (summary) |
| Testing | pytest, pytest-cov, Playwright |
| Email | SMTP with [Mailpit](https://mailpit.axllent.org/) for development |
| Package Managers | [`uv`](https://github.com/astral-sh/uv) (Python), npm (JavaScript) |

---

## Installation

**1. Start the services**
- **MySQL:** create an empty database (the backend creates the tables when it starts)
- **Mailpit:** the app's emails show up at http://localhost:8025
- **Ollama:** run `ollama pull llama3.2`
- **Whisper:** download `config.json`, `model.bin`, `tokenizer.json` and `vocabulary.txt` from [Systran/faster-whisper-base](https://huggingface.co/Systran/faster-whisper-base) into `backend/models/whisper-base/`

**2. Create `backend/.env`** (never commit it)

| Setting | Value |
|---------|-------|
| `DATABASE_URL` | `mysql+pymysql://USER:PASSWORD@localhost:3306/DB_NAME` |
| `JWT_SECRET` | A long random secret |
| `SMTP_HOST`, `SMTP_PORT` | `localhost`, `1025` (Mailpit) |
| `MAIL_FROM` | The "from" address of the app's emails |
| `FRONTEND_URL` | `http://localhost:3000` |
| `OLLAMA_URL` | `http://localhost:11434` |
| `OLLAMA_MODEL` | `llama3.2` |
| `WHISPER_MODEL_PATH` | `models/whisper-base` |
| `RATE_LIMIT_SKIP_LOCALHOST` | Optional: `true` only for running the e2e tests locally |

**3. Create `frontend/.env.local`**

```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

**4. Run the app**

```bash
# backend → http://localhost:8000
cd backend
uv sync
uv run uvicorn app.main:app --reload

# frontend → http://localhost:3000
cd frontend
npm install
npm run dev
```

**5. Run the tests**

```bash
# backend
cd backend
uv run pytest --cov

# frontend: stop npm run dev first, then
cd frontend
npm run e2e:serve     # terminal 1 (production build)
npm run test:e2e      # terminal 2
```

---

## Documentation
- [Software Requirements Specification (SRS)](docs/SRS.md)
- [Workflow diagrams](mermaid/diagrams.md)
- [User guide](user-guide/USER-GUIDE.md)
- [Security](SECURITY.md)

---

## Author
**Mitra Sreekandan**  
BE CSE (2024 - 2028) — Sri Krishna College of Technology (SKCT)
