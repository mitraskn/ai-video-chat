# Sending emails with Python's built-in smtplib (Mailpit in development).
import logging
import os
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

# Importing app.database loads backend/.env (SMTP_HOST, MAIL_FROM, ... become available).
import app.database  # noqa: F401

logger = logging.getLogger(__name__)


def get_setting(name: str) -> str:
    """Read a setting from backend/.env, with a clear error if it is missing."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set in backend/.env")
    return value


def send_email(to: str, subject: str, body: str) -> None:
    """Send one plain-text email. Raises an error if sending fails."""
    message = EmailMessage()
    message["From"] = get_setting("MAIL_FROM")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    # timeout=10: don't wait forever if the mail server doesn't answer.
    # "with" closes the connection afterwards, even if an error happens.
    with smtplib.SMTP(get_setting("SMTP_HOST"), int(get_setting("SMTP_PORT")), timeout=10) as smtp:
        smtp.send_message(message)


def send_verification_email(email: str, name: str, token: str) -> None:
    """Email the user their verification link. Never raises: errors are only logged,
    so a broken mail server can't break sign-up.

    Takes plain values (not a User object) because it runs as a background task,
    after the request's database session is already closed.
    """
    try:
        # urlencode makes the token safe to put in a URL
        link = f"{get_setting('BACKEND_URL')}/verify?{urlencode({'token': token})}"
        body = (
            f"Hi {name},\n\n"
            f"Please verify your email by opening this link:\n{link}\n\n"
            "The link expires in 24 hours.\n"
        )
        send_email(email, "Verify your email", body)
    except Exception:
        # logger.exception also logs the full error details for debugging
        logger.exception("Could not send verification email")


def send_password_reset_email(email: str, name: str, token: str) -> None:
    """Email the user a link to choose a new password. Never raises (like above)."""
    try:
        # The link opens the FRONTEND page, which shows the new-password form
        link = f"{get_setting('FRONTEND_URL')}/reset-password?{urlencode({'token': token})}"
        body = (
            f"Hi {name},\n\n"
            f"Someone asked to reset the password for your account. To choose a new password, open this link:\n{link}\n\n"
            "The link expires in 30 minutes and works only once.\n"
            "If you didn't ask for this, you can ignore this email; your password stays the same.\n"
        )
        send_email(email, "Reset your password", body)
    except Exception:
        logger.exception("Could not send password reset email")
