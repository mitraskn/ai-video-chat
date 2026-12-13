# Password rules for NEW passwords (sign-up and change password).
# Login has no rules on purpose: older accounts must still be able to log in.
from functools import lru_cache
from pathlib import Path

MIN_LENGTH = 10
MAX_BYTES = 72  # bcrypt only uses the first 72 bytes
COMMON_PASSWORDS_FILE = Path(__file__).with_name("common_passwords.txt")


@lru_cache  # read the file only once
def _common_passwords() -> frozenset[str]:
    lines = COMMON_PASSWORDS_FILE.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip() and not line.startswith("#"))


def is_common(password: str) -> bool:
    """True if the password is on the list of very common passwords (capitals ignored)."""
    return password.lower() in _common_passwords()


def contains_email_name(password: str, email: str) -> bool:
    """True if the password contains the part of the email before the @ (4+ characters).

    e.g. email "mitra.k@example.com" and password "mitra.k2026!" → True
    """
    name = email.split("@")[0].lower()
    return len(name) >= 4 and name in password.lower()
