# Login logic: checking passwords, creating JWTs and reading the logged-in user.
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy.orm import Session

# Importing app.database also loads backend/.env (so JWT_SECRET is available).
from app.database import get_db
from app.models.user import User
from app.services import passwords, rate_limit
from app.services.user import get_user_by_email, hash_password

ALGORITHM = "HS256"
TOKEN_LIFETIME = timedelta(days=1)
VERIFY_TOKEN_LIFETIME = timedelta(hours=24)
RESET_TOKEN_LIFETIME = timedelta(minutes=30)  # the "forgot password" link
COOKIE_NAME = "access_token"

# Every token says what it is for. Login and verify tokens are signed with the
# same secret, so without this check the verify link from an email could be
# used as a login cookie (and a login token could verify an email).
PURPOSE_ACCESS = "access"
PURPOSE_VERIFY = "verify"
PURPOSE_RESET = "reset"

# A real bcrypt hash of a random throwaway password. When the email is unknown
# we still check the password against this, so a wrong email takes as long as a
# wrong password and attackers can't tell which emails exist by timing replies.
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode("utf-8")


# A short or guessable JWT_SECRET can be cracked offline from one token, and then
# anyone could make a login token for any user. 32+ random characters is safe.
MIN_SECRET_LENGTH = 32
MAKE_SECRET_COMMAND = 'uv run python -c "import secrets; print(secrets.token_urlsafe(48))"'


def _get_secret() -> str:
    secret = os.getenv("JWT_SECRET")
    # Clear errors without ever printing the secret value
    if not secret:
        raise RuntimeError("JWT_SECRET is not set in backend/.env")
    if len(secret) < MIN_SECRET_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET in backend/.env is too short (at least {MIN_SECRET_LENGTH} characters). "
            f"Make a new one with: {MAKE_SECRET_COMMAND}"
        )
    return secret


def check_jwt_secret() -> None:
    """Called when the server starts: stop right away if JWT_SECRET is missing or weak."""
    _get_secret()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def login_user(db: Session, email: str, password: str, ip: str | None) -> User | None:
    """Like authenticate_user, but with limits on wrong passwords (rate_limit.py).

    Too many recent failures for this account or this IP → RateLimitedError (429),
    checked BEFORE the password, so a locked account can't be guessed at all.
    """
    account = email.lower()
    rate_limit.LOGIN_FAILURES_PER_ACCOUNT.check(account)
    rate_limit.LOGIN_FAILURES_PER_IP.check(ip)
    user = authenticate_user(db, email, password)
    if user is None:
        rate_limit.LOGIN_FAILURES_PER_ACCOUNT.add(account)
        rate_limit.LOGIN_FAILURES_PER_IP.add(ip)
        return None
    rate_limit.LOGIN_FAILURES_PER_ACCOUNT.forget(account)  # the right password clears the count
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """Return the user if email and password are right, otherwise None."""
    user = get_user_by_email(db, email)
    if user is None:
        verify_password(password, _DUMMY_HASH)  # same work as a real check (see above)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


class PasswordChangeError(Exception):
    """The password change was refused; .message says why (shown to the user)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    """Replace the user's password after checking the current one."""
    # Someone with a stolen cookie must not be able to guess the current password
    rate_limit.PASSWORD_CHANGE_FAILURES_PER_USER.check(str(user.id))
    if not verify_password(current_password, user.password_hash):
        rate_limit.PASSWORD_CHANGE_FAILURES_PER_USER.add(str(user.id))
        raise PasswordChangeError("Current password is incorrect")
    # Compare against the stored hash (we never have the old plain password saved).
    if verify_password(new_password, user.password_hash):
        raise PasswordChangeError("New password must be different from the current password")
    if passwords.contains_email_name(new_password, user.email):
        raise PasswordChangeError("Password must not contain your email name")
    user.password_hash = hash_password(new_password)
    # Every login made with the OLD password stops working (e.g. a copied token).
    # The router gives this browser a fresh cookie, so the user stays logged in here.
    user.token_version += 1
    db.commit()


def end_all_sessions(db: Session, user: User) -> None:
    """Log the user out everywhere: every login token made so far stops working."""
    user.token_version += 1
    db.commit()


@dataclass
class AccessToken:
    """What a valid login token says (signature and expiry already checked)."""

    user_id: int
    version: int  # the user's token_version when the token was made
    expires_at: datetime


def _create_token(user_id: int, purpose: str, lifetime: timedelta, **extra) -> str:
    payload = {
        # "sub" (subject) = who the token is for. PyJWT requires it to be a string.
        "sub": str(user_id),
        "purpose": purpose,
        # "exp" (expires): PyJWT automatically rejects the token after this time.
        "exp": datetime.now(timezone.utc) + lifetime,
        **extra,
    }
    return jwt.encode(payload, _get_secret(), algorithm=ALGORITHM)


def _decode(token: str, purpose: str) -> dict | None:
    """The token's contents if it is valid and has the right purpose, otherwise None."""
    try:
        # Checks the signature AND the expiry; raises if either is wrong.
        # algorithms=[...] stops attackers from choosing a weaker algorithm.
        payload = jwt.decode(token, _get_secret(), algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        # Covers bad format, bad signature and expired tokens.
        return None
    if payload.get("purpose") != purpose:
        return None
    return payload


def _read_token(token: str, purpose: str) -> int | None:
    """Return the user id from a valid token with the right purpose, otherwise None."""
    payload = _decode(token, purpose)
    try:
        return int(payload["sub"]) if payload else None
    except (KeyError, ValueError):
        return None


def read_access_token(token: str | None) -> AccessToken | None:
    """A valid login token's contents, or None. Does NOT look at the database:
    use user_for_access_token to also check that the token wasn't ended."""
    payload = _decode(token, PURPOSE_ACCESS) if token else None
    if payload is None:
        return None
    try:
        version = payload["ver"]
        if not isinstance(version, int):
            return None  # e.g. a token from before versions existed
        expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        return AccessToken(user_id=int(payload["sub"]), version=version, expires_at=expires_at)
    except (KeyError, ValueError, TypeError):
        return None


def user_id_from_access_token(token: str | None) -> int | None:
    """The user id inside a valid login token (signature + expiry only), or None.
    Used for quick checks that must not touch the database (upload_guard.py)."""
    access = read_access_token(token)
    return access.user_id if access else None


def user_for_access_token(db: Session, token: str | None) -> User | None:
    """The logged-in user for this token, or None if the token is invalid, expired,
    for a deleted user, or ENDED (logout / password change raised the version)."""
    access = read_access_token(token)
    if access is None:
        return None
    user = db.get(User, access.user_id)
    if user is None or user.token_version != access.version:
        return None
    return user


def create_access_token(user_id: int, version: int) -> str:
    """A login token for the user; version = the user's current token_version."""
    return _create_token(user_id, PURPOSE_ACCESS, TOKEN_LIFETIME, ver=version)


def set_login_cookie(response: Response, user: User) -> None:
    """Put a fresh login token for the user in the httpOnly cookie."""
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_access_token(user.id, user.token_version),
        httponly=True,  # JavaScript can't read it, so XSS can't steal the token
        samesite="lax",  # not sent on cross-site POSTs (helps against CSRF)
        max_age=int(TOKEN_LIFETIME.total_seconds()),  # 1 day, like the JWT
        secure=False,  # TODO: set True in production (HTTPS only); see SECURITY.md
    )


def delete_login_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, httponly=True, samesite="lax")


def create_verification_token(user_id: int) -> str:
    return _create_token(user_id, PURPOSE_VERIFY, VERIFY_TOKEN_LIFETIME)


def verify_email_token(db: Session, token: str) -> bool:
    """Mark the user as verified if the token is valid. Returns True on success."""
    user_id = _read_token(token, PURPOSE_VERIFY)
    if user_id is None:
        return False
    user = db.get(User, user_id)
    if user is None:  # account deleted after the email was sent
        return False
    user.is_verified = True  # already verified? Setting it again is harmless.
    db.commit()
    return True


class PasswordResetError(Exception):
    """The reset link can't be used; .message says why (shown to the user)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


RESET_LINK_INVALID = "Link invalid or expired"


def create_reset_token(user: User) -> str:
    """The token inside the "forgot password" email link.

    It carries the user's CURRENT token_version. A successful reset raises the
    version, so the same link can't be used twice (and logout / password change
    also cancel links that were never used).
    """
    return _create_token(user.id, PURPOSE_RESET, RESET_TOKEN_LIFETIME, ver=user.token_version)


def reset_password(db: Session, token: str, new_password: str) -> User:
    """Set a new password from a reset link. Returns the user, or raises PasswordResetError.

    new_password already passed the sign-up rules (ResetPasswordRequest).
    """
    payload = _decode(token, PURPOSE_RESET)  # checks signature, expiry and purpose
    try:
        user = db.get(User, int(payload["sub"])) if payload else None
    except (KeyError, ValueError, TypeError):
        user = None
    # Wrong version = the link was already used, or the user logged out / changed password since
    if user is None or payload.get("ver") != user.token_version:
        raise PasswordResetError(RESET_LINK_INVALID)
    if passwords.contains_email_name(new_password, user.email):
        raise PasswordResetError("Password must not contain your email name")
    user.password_hash = hash_password(new_password)
    user.token_version += 1  # ends every old login AND makes this link unusable
    # The link came from the user's inbox, so they clearly own this email.
    user.is_verified = True
    db.commit()
    return user


def get_current_user(
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency: the logged-in user, or 401.

    Use in private endpoints like: user: User = Depends(get_current_user)
    """
    user = user_for_access_token(db, access_token)
    if user is None:  # missing, bad, expired, ended (logout / new password), or user deleted
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
