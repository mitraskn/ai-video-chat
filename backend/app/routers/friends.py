# Friends endpoints. All are private: get_current_user returns 401 if not logged in.
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.friends import FriendRequestCreate, FriendRequestOut, PersonOut, PublicUser
from app.services import friends as friends_service
from app.services.auth import get_current_user

router = APIRouter(tags=["friends"])


def to_http_error(error: friends_service.FriendRequestError) -> HTTPException:
    """Turn a service error into the matching HTTP error."""
    if isinstance(error, friends_service.UserNotFoundError):
        return HTTPException(status_code=404, detail=error.message)
    if isinstance(error, friends_service.NotReceiverError):
        return HTTPException(status_code=403, detail=error.message)
    return HTTPException(status_code=400, detail=error.message)


@router.get("/users", response_model=list[PersonOut])
def list_users(
    search: str = "",
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    return friends_service.search_users(db, me, search)


@router.post("/friend-requests", response_model=FriendRequestOut, status_code=201)
def send_friend_request(
    data: FriendRequestCreate,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    try:
        return friends_service.send_request(db, me, data.receiver_id)
    except friends_service.FriendRequestError as error:
        raise to_http_error(error)


@router.get("/friend-requests/incoming", response_model=list[FriendRequestOut])
def incoming_friend_requests(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return friends_service.incoming_requests(db, me)


@router.get("/friend-requests/outgoing", response_model=list[FriendRequestOut])
def outgoing_friend_requests(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return friends_service.outgoing_requests(db, me)


@router.post("/friend-requests/{request_id}/accept", response_model=FriendRequestOut)
def accept_friend_request(
    request_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_user)
):
    try:
        return friends_service.answer_request(db, me, request_id, accept=True)
    except friends_service.FriendRequestError as error:
        raise to_http_error(error)


@router.post("/friend-requests/{request_id}/reject", response_model=FriendRequestOut)
def reject_friend_request(
    request_id: int, db: Session = Depends(get_db), me: User = Depends(get_current_user)
):
    try:
        return friends_service.answer_request(db, me, request_id, accept=False)
    except friends_service.FriendRequestError as error:
        raise to_http_error(error)


@router.get("/friends", response_model=list[PublicUser])
def list_friends(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return friends_service.list_friends(db, me)
