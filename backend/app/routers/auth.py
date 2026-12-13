# Auth endpoints: sign-up, email verification, login, logout and forgot/reset password.
import anyio.from_thread
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.user import (
    ForgotPasswordRequest,
    LoginRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SignupRequest,
    UserOut,
)
from app.services import auth as auth_service
from app.services import email as email_service
from app.services import rate_limit, signaling
from app.services import user as user_service

router = APIRouter(tags=["auth"])

RESEND_MESSAGE = "If that email is registered and not yet verified, we sent a new link."
FORGOT_MESSAGE = "If an account exists for this email, we sent a reset link"


def queue_verification_email(background_tasks: BackgroundTasks, user) -> None:
    # BackgroundTasks runs the function AFTER the response is sent, so the user
    # doesn't wait for the mail server (and reply timing reveals nothing).
    token = auth_service.create_verification_token(user.id)
    background_tasks.add_task(email_service.send_verification_email, user.email, user.name, token)


# Public endpoint: the user can't be logged in before they have an account.
@router.post("/signup", response_model=UserOut, status_code=201)
def signup(
    data: SignupRequest, request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    # Limit new accounts per IP address (429 when over the limit, see rate_limit.py)
    rate_limit.SIGNUPS_PER_IP.check_and_add(rate_limit.client_ip(request))
    try:
        user = user_service.create_user(db, data)
    except user_service.EmailAlreadyRegisteredError:
        raise HTTPException(status_code=400, detail="Email already registered")
    queue_verification_email(background_tasks, user)
    return user


# Public endpoint: opened from the link in the email (a plain browser GET).
@router.get("/verify")
def verify(token: str, db: Session = Depends(get_db)):
    ok = auth_service.verify_email_token(db, token)
    frontend = email_service.get_setting("FRONTEND_URL")
    # 303 "See Other": tells the browser to open the login page with a normal GET
    return RedirectResponse(f"{frontend}/login?verified={1 if ok else 0}", status_code=303)


# Public endpoint: unverified users can't log in, so this can't require login.
@router.post("/resend-verification")
def resend_verification(
    data: ResendVerificationRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Against inbox flooding: 1 per email every 2 min, and a limit per IP. The limits
    # apply whether or not the email has an account, so they reveal nothing.
    rate_limit.RESEND_PER_EMAIL.check(data.email.lower())
    rate_limit.RESEND_PER_IP.check_and_add(rate_limit.client_ip(request))
    rate_limit.RESEND_PER_EMAIL.add(data.email.lower())
    user = user_service.get_user_by_email(db, data.email)
    if user is not None and not user.is_verified:
        queue_verification_email(background_tasks, user)
    # Same reply in every case, so nobody can find out which emails exist.
    return {"detail": RESEND_MESSAGE}


# Public endpoint: this is how the user gets logged in.
@router.post("/login", response_model=UserOut)
def login(data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    # Wrong passwords are limited per account and per IP (429, see rate_limit.py)
    user = auth_service.login_user(db, data.email, data.password, rate_limit.client_ip(request))
    if user is None:
        # Same message for wrong email and wrong password, so nobody can
        # find out which emails have accounts.
        raise HTTPException(status_code=401, detail="Invalid email or password")
    # Checked only AFTER the password is right, so this reveals nothing to strangers.
    if not user.is_verified:
        raise HTTPException(status_code=403, detail="Please verify your email first")

    auth_service.set_login_cookie(response, user)
    return user


# Public endpoint: logging out must work even if the token already expired.
@router.post("/logout")
def logout(
    response: Response,
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    user = auth_service.user_for_access_token(db, access_token)
    if user is not None:
        # Really end the login: every token made so far stops working (on ALL
        # devices, also copies), and the open call connection is closed.
        auth_service.end_all_sessions(db, user)
        # This endpoint runs in a worker thread; the WebSocket lives on the event loop
        anyio.from_thread.run(signaling.hub.close_user, user.id, "Logged out")
    auth_service.delete_login_cookie(response)
    return {"detail": "Logged out"}


# Public endpoint: the user forgot their password, so they can't be logged in.
@router.post("/forgot-password")
def forgot_password(
    data: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Same limits as resend-verification (1 per email every 2 min + per IP). They
    # apply whether or not the email has an account, so they reveal nothing.
    rate_limit.FORGOT_PER_EMAIL.check(data.email)
    rate_limit.FORGOT_PER_IP.check_and_add(rate_limit.client_ip(request))
    rate_limit.FORGOT_PER_EMAIL.add(data.email)
    user = user_service.get_user_by_email(db, data.email)
    if user is not None:
        token = auth_service.create_reset_token(user)
        # Sent after the reply (BackgroundTasks), so reply timing reveals nothing
        background_tasks.add_task(email_service.send_password_reset_email, user.email, user.name, token)
    # Same reply in every case, so nobody can find out which emails have accounts.
    return {"detail": FORGOT_MESSAGE}


# Public endpoint: opened from the link in the reset email.
@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    rate_limit.RESET_PER_IP.check_and_add(rate_limit.client_ip(request))
    try:
        user = auth_service.reset_password(db, data.token, data.new_password)
    except auth_service.PasswordResetError as error:
        raise HTTPException(status_code=400, detail=error.message)
    # Every old login has ended; also close the user's open call connection (like logout)
    anyio.from_thread.run(signaling.hub.close_user, user.id, "Password reset")
    return {"detail": "Password changed"}
