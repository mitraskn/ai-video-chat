# User logic: creating accounts and hashing passwords. No HTTP code here.
import bcrypt
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.call import AUDIO, VIDEO, Call
from app.models.friend_request import ACCEPTED, FriendRequest
from app.models.user import User
from app.schemas.user import ProfileUpdate, SignupRequest


class EmailAlreadyRegisteredError(Exception):
    """Raised when someone signs up with an email that is already used."""


def hash_password(password: str) -> str:
    # gensalt() adds random salt, so the same password gives a different hash each time.
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")  # store as text in MySQL


def get_user_by_email(db: Session, email: str) -> User | None:
    # Emails are stored lowercase, so look them up lowercase too.
    return db.query(User).filter(User.email == email.lower()).first()


def create_user(db: Session, data: SignupRequest) -> User:
    email = data.email.lower()
    if get_user_by_email(db, email) is not None:
        raise EmailAlreadyRegisteredError()

    user = User(name=data.name, email=email, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Two sign-ups with the same email at the same moment: the unique
        # constraint in the database catches the one our check above missed.
        db.rollback()
        raise EmailAlreadyRegisteredError()
    db.refresh(user)  # reload so id and created_at are filled in
    return user


def update_profile(db: Session, user: User, changes: ProfileUpdate) -> User:
    """Save only the profile fields that were actually sent."""
    # exclude_unset=True leaves out fields missing from the request body,
    # so e.g. {"bio": "Hi"} changes the bio and keeps the name and city.
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


def count_friends(db: Session, user: User) -> int:
    """Number of accepted friend requests the user is part of (either side)."""
    return (
        db.query(func.count(FriendRequest.id))
        .filter(
            FriendRequest.status == ACCEPTED,
            or_(FriendRequest.sender_id == user.id, FriendRequest.receiver_id == user.id),
        )
        .scalar()
    )


def count_calls(db: Session, user: User, call_type: str) -> int:
    """Number of saved calls of one type ("video" or "audio"), any status,
    where the user was caller or callee."""
    return (
        db.query(func.count(Call.id))
        .filter(or_(Call.caller_id == user.id, Call.callee_id == user.id))
        .filter(Call.call_type == call_type)
        .scalar()
    )


def get_profile_data(db: Session, user: User) -> dict:
    """Everything GET/PUT /profile send back (the shape of ProfileOut)."""
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "is_verified": user.is_verified,
        "bio": user.bio,
        "city": user.city,
        "created_at": user.created_at,
        "friends_count": count_friends(db, user),
        "video_calls_count": count_calls(db, user, VIDEO),
        "audio_calls_count": count_calls(db, user, AUDIO),
    }
