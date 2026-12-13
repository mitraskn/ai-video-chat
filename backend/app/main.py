from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.database import Base, SessionLocal, engine
from app.routers import auth, calls, friends, profile, ws
from app.services import auth as auth_service
from app.services import rate_limit
from app.services.upload_guard import UploadGuardMiddleware
from app.services.ai import pipeline


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Refuse to start with a missing or weak JWT_SECRET (clear message, no secret shown)
    auth_service.check_jwt_secret()
    # Runs once when the server starts: create any missing tables in MySQL.
    # (create_all never deletes or changes existing tables.)
    Base.metadata.create_all(bind=engine)
    # Summaries left "processing" by a restart will never finish: mark them failed
    with SessionLocal() as db:
        pipeline.fail_stale_summaries(db)
    yield  # the app runs while we're paused here


# The main FastAPI application. Each feature's router is included below.
app = FastAPI(title="AI Video & Audio Chat API", lifespan=lifespan)

# Checks the login and size of recording uploads BEFORE they are read (see
# upload_guard.py). Added before CORS, so its 401/413 replies still get CORS headers.
app.add_middleware(UploadGuardMiddleware)

# CORS: the browser only lets the frontend (another origin: port 3000) call this
# API if we allow it here. allow_credentials=True lets the login cookie be sent.
# (With credentials, the origin must be listed exactly; "*" is not allowed.)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(rate_limit.RateLimitedError)
async def too_many_requests(request: Request, error: rate_limit.RateLimitedError):
    # Any endpoint that goes over a limit (see app/services/rate_limit.py) ends here:
    # 429 "Too Many Requests", and Retry-After tells the client how long to wait.
    return JSONResponse(
        status_code=429,
        content={"detail": error.message},
        headers={"Retry-After": str(error.retry_after)},
    )


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(friends.router)
app.include_router(calls.router)
app.include_router(ws.router)


@app.get("/health")
async def health():
    # Simple check that the server is running.
    return {"status": "ok"}
