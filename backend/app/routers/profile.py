# Profile endpoints: view and change your own profile and password.
import anyio.from_thread
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.user import ChangePasswordRequest, ProfileOut, ProfileUpdate
from app.services import auth as auth_service
from app.services import signaling
from app.services import user as user_service
from app.services.auth import get_current_user

router = APIRouter(tags=["profile"])

# All routes are private: get_current_user returns 401 if not logged in.
# There is no user id in the URL, so a user can only ever reach their own profile.
# FastAPI gives get_current_user and each endpoint the SAME session
# (one per request), so current_user can be saved through it.


@router.get("/profile", response_model=ProfileOut)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return user_service.get_profile_data(db, current_user)


@router.put("/profile", response_model=ProfileOut)
def update_profile(
    data: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = user_service.update_profile(db, current_user, data)
    return user_service.get_profile_data(db, user)


@router.post("/profile/change-password")
def change_password(
    data: ChangePasswordRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        auth_service.change_password(db, current_user, data.current_password, data.new_password)
    except auth_service.PasswordChangeError as error:
        raise HTTPException(status_code=400, detail=error.message)
    # The new password ended every old login (also copied tokens). This browser gets
    # a fresh cookie, so the user stays logged in here; open call connections close
    # (the frontend opens a new one right away).
    auth_service.set_login_cookie(response, current_user)
    anyio.from_thread.run(signaling.hub.close_user, current_user.id, "Password changed")
    return {"message": "Password changed"}
