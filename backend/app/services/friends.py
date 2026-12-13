# Friends logic: searching users, sending and answering requests, listing friends.
# No HTTP code here: problems are raised as the errors below, and the router
# turns them into HTTP status codes.
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.friend_request import ACCEPTED, PENDING, REJECTED, FriendRequest
from app.models.user import User

MAX_SEARCH_RESULTS = 50


class FriendRequestError(Exception):
    """Base class: every error carries a message for the user."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidFriendRequestError(FriendRequestError):
    """The request isn't allowed (to yourself, duplicate, already answered...)."""


class UserNotFoundError(FriendRequestError):
    """The other user / the request doesn't exist."""


class NotReceiverError(FriendRequestError):
    """Someone other than the receiver tried to accept or reject."""


def _requests_between(db: Session, user_id: int, other_id: int, status: str):
    """Query for requests with this status between two users, in EITHER direction."""
    return db.query(FriendRequest).filter(
        FriendRequest.status == status,
        or_(
            (FriendRequest.sender_id == user_id) & (FriendRequest.receiver_id == other_id),
            (FriendRequest.sender_id == other_id) & (FriendRequest.receiver_id == user_id),
        ),
    )


def are_friends(db: Session, user_id: int, other_id: int) -> bool:
    """True if an accepted friend request exists between the two users."""
    return _requests_between(db, user_id, other_id, ACCEPTED).first() is not None


def _relationships(db: Session, me: User) -> dict[int, str]:
    """Map other user id → my relationship with them (users not in the map: "none")."""
    requests = (
        db.query(FriendRequest)
        .filter(
            or_(FriendRequest.sender_id == me.id, FriendRequest.receiver_id == me.id),
            # Rejected requests don't count: after a rejection you're back to "none"
            FriendRequest.status.in_([PENDING, ACCEPTED]),
        )
        .all()
    )
    result: dict[int, str] = {}
    for req in requests:
        other_id = req.receiver_id if req.sender_id == me.id else req.sender_id
        if req.status == ACCEPTED:
            result[other_id] = "friends"
        elif result.get(other_id) != "friends":  # "friends" wins over a pending request
            result[other_id] = "request_sent" if req.sender_id == me.id else "request_received"
    return result


def search_users(db: Session, me: User, search: str = "") -> list[dict]:
    """Verified users except me, found by name, or by their FULL exact email.

    Privacy: results never contain emails, and a part of an email finds nobody,
    so nobody can collect other users' email addresses by searching.
    """
    query = db.query(User).filter(User.id != me.id, User.is_verified.is_(True))
    search = search.strip().lower()
    if "@" in search:
        # Looks like an email: only an exact match (emails are stored lowercase)
        query = query.filter(User.email == search)
    elif search:
        # Case-insensitive "contains" on the NAME only. autoescape=True treats
        # % and _ in the search as normal characters instead of SQL wildcards.
        query = query.filter(func.lower(User.name).contains(search, autoescape=True))
    users = query.order_by(User.name).limit(MAX_SEARCH_RESULTS).all()

    relationships = _relationships(db, me)
    return [{"id": u.id, "name": u.name, "relationship": relationships.get(u.id, "none")} for u in users]


def send_request(db: Session, me: User, receiver_id: int) -> FriendRequest:
    if receiver_id == me.id:
        raise InvalidFriendRequestError("You can't send a friend request to yourself")

    receiver = db.get(User, receiver_id)
    if receiver is None or not receiver.is_verified:
        raise UserNotFoundError("User not found")

    if _requests_between(db, me.id, receiver_id, ACCEPTED).first():
        raise InvalidFriendRequestError("You are already friends")

    pending = _requests_between(db, me.id, receiver_id, PENDING).first()
    if pending is not None:
        if pending.sender_id == me.id:
            raise InvalidFriendRequestError("Friend request already sent")
        raise InvalidFriendRequestError(
            "This user already sent you a friend request. Accept it instead."
        )

    # Earlier REJECTED requests don't block: a new row is created.
    request = FriendRequest(sender_id=me.id, receiver_id=receiver_id, status=PENDING)
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def incoming_requests(db: Session, me: User) -> list[FriendRequest]:
    """Pending requests sent to me, newest first."""
    return (
        db.query(FriendRequest)
        .filter(FriendRequest.receiver_id == me.id, FriendRequest.status == PENDING)
        .order_by(FriendRequest.created_at.desc(), FriendRequest.id.desc())
        .all()
    )


def outgoing_requests(db: Session, me: User) -> list[FriendRequest]:
    """Pending requests I sent that are not answered yet, newest first."""
    return (
        db.query(FriendRequest)
        .filter(FriendRequest.sender_id == me.id, FriendRequest.status == PENDING)
        .order_by(FriendRequest.created_at.desc(), FriendRequest.id.desc())
        .all()
    )


def answer_request(db: Session, me: User, request_id: int, accept: bool) -> FriendRequest:
    """Accept or reject a request. Only its receiver may do this."""
    request = db.get(FriendRequest, request_id)
    if request is None:
        raise UserNotFoundError("Friend request not found")
    if request.receiver_id != me.id:
        raise NotReceiverError("Only the receiver can accept or reject this request")
    if request.status != PENDING:
        raise InvalidFriendRequestError("This request was already answered")

    request.status = ACCEPTED if accept else REJECTED
    db.commit()
    db.refresh(request)
    return request


def list_friends(db: Session, me: User) -> list[User]:
    """Everyone with an accepted request with me, whoever sent it."""
    accepted = (
        db.query(FriendRequest)
        .filter(
            FriendRequest.status == ACCEPTED,
            or_(FriendRequest.sender_id == me.id, FriendRequest.receiver_id == me.id),
        )
        .all()
    )
    friend_ids = {r.receiver_id if r.sender_id == me.id else r.sender_id for r in accepted}
    if not friend_ids:
        return []
    return db.query(User).filter(User.id.in_(friend_ids)).order_by(User.name).all()
