# Shapes of the user data coming in (sign-up) and going out (UserOut).
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints, field_validator, model_validator

from app.services import passwords

# A user's display name. Spaces at the start/end are removed FIRST, then the
# length is checked, so a name of only spaces ("   ") becomes "" and is rejected.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _fits_bcrypt(value: str) -> str:
    # bcrypt only accepts up to 72 bytes (not characters: emoji etc. use several bytes).
    if len(value.encode("utf-8")) > passwords.MAX_BYTES:
        raise ValueError("Password is too long (max 72 bytes)")
    return value


def _not_common(value: str) -> str:
    if passwords.is_common(value):
        raise ValueError("This password is too common, please choose another one")
    return value


# The rules for a NEW password, shared by sign-up and change-password:
# at least 10 characters, at most 72 bytes, and not a very common password.
# (Not containing your email name is checked where the email is known.)
NewPassword = Annotated[
    str,
    Field(min_length=passwords.MIN_LENGTH),
    AfterValidator(_fits_bcrypt),
    AfterValidator(_not_common),
]


def _empty_to_none(value: str | None) -> str | None:
    # An empty (or spaces-only) bio/city means "no bio/city": store NULL.
    return value or None


# Optional profile text: spaces trimmed, max length checked, "" saved as None.
# (The length rule sits on the inner "str" because it can't apply to None.)
Bio = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None,
    AfterValidator(_empty_to_none),
]
City = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None,
    AfterValidator(_empty_to_none),
]


class SignupRequest(BaseModel):
    """Data the user sends to create an account."""

    name: Name
    email: EmailStr  # Pydantic rejects anything that isn't a valid email
    password: NewPassword

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        # "Bob@X.com" and "bob@x.com" are the same account, so always store lowercase.
        return value.lower()

    @model_validator(mode="after")
    def password_without_email_name(self):
        # Runs after the single fields are checked, so both email and password are known
        if passwords.contains_email_name(self.password, self.email):
            raise ValueError("Password must not contain your email name")
        return self


class LoginRequest(BaseModel):
    """Data the user sends to log in."""

    email: EmailStr
    # No length rules here on purpose: a wrong password of any length
    # should get the normal 401 "Invalid email or password", not a 422.
    password: str

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        # Emails are stored lowercase, so "Alice@X.com" must match "alice@x.com".
        return value.lower()


class ResendVerificationRequest(BaseModel):
    """Email address to send a new verification link to."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()


class ForgotPasswordRequest(BaseModel):
    """Email address to send a password reset link to."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()


class ResetPasswordRequest(BaseModel):
    """The token from the reset link, and the new password (same rules as sign-up)."""

    token: str
    new_password: NewPassword


class ProfileUpdate(BaseModel):
    """Data the user sends to change their profile.

    Every field is optional: only the fields actually sent are changed
    (the service uses model_dump(exclude_unset=True) to find them).
    There is no email field: any "email" sent in the body is simply ignored,
    so the email can't be changed here.
    """

    # None default = "not sent". A name that IS sent must still be non-empty.
    name: Name | None = None
    bio: Bio = None
    city: City = None

    @field_validator("name")
    @classmethod
    def name_not_null(cls, value: str | None) -> str:
        # Sending "name": null would try to save NULL in a NOT NULL column.
        if value is None:
            raise ValueError("Name cannot be empty")
        return value


class ChangePasswordRequest(BaseModel):
    """Data the user sends to change their password."""

    # No rules on the current password: a wrong one of any length gets a 400.
    current_password: str
    new_password: NewPassword


class UserOut(BaseModel):
    """Data we send back. Deliberately has NO password field."""

    id: int
    name: str
    email: EmailStr
    is_verified: bool

    # Lets Pydantic read data straight from a SQLAlchemy User object
    model_config = {"from_attributes": True}


class ProfileOut(UserOut):
    """Your own profile: UserOut plus profile details and counts."""

    bio: str | None
    city: str | None
    created_at: datetime
    friends_count: int
    video_calls_count: int
    audio_calls_count: int
