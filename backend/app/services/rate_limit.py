# Limits on how often auth requests can be made, against password guessing and
# spam (sign-up, login, resend-verification, change-password, forgot/reset password).
#
# Kept in memory, like the call hub: it works for ONE server process and starts
# empty after a restart. Over a limit, RateLimitedError is raised; app/main.py
# turns it into a 429 "Too Many Requests" reply with a Retry-After header.
import math
import os
import threading
import time
from collections import deque

from fastapi import Request

# Which requests come from this computer (for RATE_LIMIT_SKIP_LOCALHOST)
LOCALHOST = {"127.0.0.1", "::1", "localhost"}


def _now() -> float:
    return time.monotonic()  # a clock that never jumps (tests replace this function)


class RateLimitedError(Exception):
    """Too many attempts: try again in retry_after seconds."""

    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


class RateLimiter:
    """Allows at most max_events per key in any window_seconds ("sliding window")."""

    def __init__(self, max_events: int, window_seconds: float, message: str):
        self.max_events = max_events
        self.window_seconds = window_seconds
        self.message = message  # shown to the user; "{minutes}" is filled in
        self._events: dict[str, deque[float]] = {}
        # Sync endpoints run in several worker threads at once: one lock per limiter
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        """The key's event times inside the window (older ones are dropped)."""
        events = self._events.setdefault(key, deque())
        while events and events[0] <= now - self.window_seconds:
            events.popleft()
        return events

    def check(self, key: str | None) -> None:
        """Raise RateLimitedError if the key already used up its limit."""
        if key is None:
            return  # nothing to limit by (e.g. localhost skipped)
        with self._lock:
            now = _now()
            events = self._recent(key, now)
            if len(events) >= self.max_events:
                # Allowed again when the oldest event leaves the window
                retry_after = max(1, math.ceil(events[0] + self.window_seconds - now))
                minutes = max(1, math.ceil(retry_after / 60))
                raise RateLimitedError(self.message.format(minutes=minutes), retry_after)

    def add(self, key: str | None) -> None:
        """Count one event for the key."""
        if key is None:
            return
        with self._lock:
            self._recent(key, _now()).append(_now())

    def check_and_add(self, key: str | None) -> None:
        """Check, then count this attempt (for limits on EVERY attempt, not only failures)."""
        self.check(key)
        self.add(key)

    def forget(self, key: str | None) -> None:
        """Clear a key (e.g. a successful login clears that account's failures)."""
        if key is None:
            return
        with self._lock:
            self._events.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


MINUTES_15 = 15 * 60

# Wrong passwords per ACCOUNT: after 5, the account is locked for a while
# (even the right password gets 429), so one account can't be guessed.
LOGIN_FAILURES_PER_ACCOUNT = RateLimiter(5, MINUTES_15, "Too many failed logins. Try again in {minutes} min.")
# Wrong passwords per IP address: stops one machine guessing many accounts.
LOGIN_FAILURES_PER_IP = RateLimiter(30, MINUTES_15, "Too many failed logins. Try again in {minutes} min.")
# Wrong CURRENT passwords per user on "change password" (stolen-cookie guessing).
PASSWORD_CHANGE_FAILURES_PER_USER = RateLimiter(
    5, MINUTES_15, "Too many wrong passwords. Try again in {minutes} min."
)
# Verification emails: 1 per email every 2 minutes, 10 per IP per 15 minutes.
RESEND_PER_EMAIL = RateLimiter(1, 2 * 60, "Please wait {minutes} min before asking for another email.")
RESEND_PER_IP = RateLimiter(10, MINUTES_15, "Too many requests. Try again in {minutes} min.")
# "Forgot password" emails: same limits as verification emails.
FORGOT_PER_EMAIL = RateLimiter(1, 2 * 60, "Please wait {minutes} min before asking for another email.")
FORGOT_PER_IP = RateLimiter(10, MINUTES_15, "Too many requests. Try again in {minutes} min.")
# Attempts to use a reset link, per IP address.
RESET_PER_IP = RateLimiter(20, MINUTES_15, "Too many attempts. Try again in {minutes} min.")
# New accounts per IP address.
SIGNUPS_PER_IP = RateLimiter(20, 10 * 60, "Too many sign-ups from your network. Try again in {minutes} min.")

ALL_LIMITERS = [
    LOGIN_FAILURES_PER_ACCOUNT,
    LOGIN_FAILURES_PER_IP,
    PASSWORD_CHANGE_FAILURES_PER_USER,
    RESEND_PER_EMAIL,
    RESEND_PER_IP,
    SIGNUPS_PER_IP,
    FORGOT_PER_EMAIL,
    FORGOT_PER_IP,
    RESET_PER_IP,
]


def reset_all() -> None:
    """Forget every count (used by the tests)."""
    for limiter in ALL_LIMITERS:
        limiter.reset()


def skip_localhost() -> bool:
    """RATE_LIMIT_SKIP_LOCALHOST=true in backend/.env: requests from this computer
    skip the PER-IP limits (for running the end-to-end tests locally).
    Must be false or removed in production (see SECURITY.md)."""
    return os.getenv("RATE_LIMIT_SKIP_LOCALHOST", "").strip().lower() in {"1", "true", "yes"}


def client_ip(request: Request) -> str | None:
    """The key for per-IP limits: the client's address, or None to skip them.

    Note: behind a reverse proxy this is the proxy's address (see SECURITY.md).
    """
    host = request.client.host if request.client else None
    if host is None or (skip_localhost() and host in LOCALHOST):
        return None
    return host
