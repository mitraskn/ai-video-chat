# Call history and call audio upload (for the AI summary).
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db, get_session_factory
from app.models.user import User
from app.schemas.calls import AudioUploadOut, CallOut
from app.services import calls as calls_service
from app.services.ai import pipeline
from app.services.auth import get_current_user

router = APIRouter(tags=["calls"])

# Which HTTP status each upload error becomes
ERROR_STATUS = {
    calls_service.CallNotFoundError: 404,
    calls_service.NotInCallError: 403,
    calls_service.InvalidAudioError: 400,
    calls_service.AudioAlreadyUploadedError: 409,
    calls_service.AudioTooLargeError: 413,
}


# Private: get_current_user returns 401 if not logged in.
@router.get("/calls", response_model=list[CallOut])
def list_calls(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    return calls_service.list_calls(db, me)


# Private: only the two people in the call may upload (checked in the service).
# 202 "Accepted": the upload worked; the summary is made afterwards in the background.
@router.post("/calls/{call_id}/audio", response_model=AudioUploadOut, status_code=202)
def upload_call_audio(
    call_id: int,
    background_tasks: BackgroundTasks,
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
    session_factory=Depends(get_session_factory),
):
    # The size and the login were already checked before the upload was read
    # (app/services/upload_guard.py). The file is copied to disk in pieces.
    try:
        summary, path = calls_service.save_call_audio(db, me, call_id, audio.content_type, audio.file)
    except calls_service.CallAudioError as error:
        raise HTTPException(status_code=ERROR_STATUS[type(error)], detail=error.message)

    # Runs after the response is sent (in a worker thread, so the server stays responsive)
    background_tasks.add_task(pipeline.process_call_audio, summary.id, path, session_factory)
    return {"call_id": call_id, "summary_status": summary.status}
