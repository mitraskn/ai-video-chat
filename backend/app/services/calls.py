# Call records: saving finished calls, reading my call history, and storing
# the uploaded call audio for the AI summary.
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.call import COMPLETED, Call
from app.models.call_summary import PROCESSING, CallSummary
from app.models.user import User

MAX_HISTORY = 50
MAX_AUDIO_BYTES = 100 * 1024 * 1024  # 100 MB
# backend/uploads/call-audio (the file is deleted after transcription)
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads" / "call-audio"


class CallAudioError(Exception):
    """Base class: every error carries a message for the user."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class CallNotFoundError(CallAudioError):
    pass


class NotInCallError(CallAudioError):
    pass


class InvalidAudioError(CallAudioError):
    pass


class AudioAlreadyUploadedError(CallAudioError):
    pass


class AudioTooLargeError(CallAudioError):
    pass


def utc_now() -> datetime:
    """Current UTC time without timezone info (MySQL DATETIME has no timezone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def save_call(
    db: Session,
    *,  # the "*" forces callers to name every argument, which avoids mix-ups
    caller_id: int,
    callee_id: int,
    call_type: str,
    status: str,
    started_at: datetime,
    answered_at: datetime | None,
    ended_at: datetime,
) -> Call:
    # Talk time only counts after the call was answered
    duration = int((ended_at - answered_at).total_seconds()) if answered_at else 0
    call = Call(
        caller_id=caller_id,
        callee_id=callee_id,
        call_type=call_type,
        status=status,
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration,
    )
    db.add(call)
    db.commit()
    db.refresh(call)
    return call


def list_calls(db: Session, me: User) -> list[dict]:
    """My calls (made or received), newest first."""
    calls = (
        db.query(Call)
        .filter(or_(Call.caller_id == me.id, Call.callee_id == me.id))
        .order_by(Call.started_at.desc(), Call.id.desc())
        .limit(MAX_HISTORY)
        .all()
    )
    result = []
    for call in calls:
        outgoing = call.caller_id == me.id
        result.append(
            {
                "id": call.id,
                "other_user": call.callee if outgoing else call.caller,
                "direction": "outgoing" if outgoing else "incoming",
                "call_type": call.call_type,
                "status": call.status,
                "started_at": call.started_at,
                "ended_at": call.ended_at,
                "duration_seconds": call.duration_seconds,
                "summary_status": call.summary.status if call.summary else None,
                "summary": call.summary.summary if call.summary else None,
            }
        )
    return result


CHUNK_BYTES = 1024 * 1024  # copy uploads in 1 MB pieces (never the whole file in memory)


def _copy_limited(source: BinaryIO, path: Path) -> int:
    """Copy the upload to path in pieces. Returns the size, or raises AudioTooLargeError
    (and deletes the half-written file) as soon as it passes MAX_AUDIO_BYTES."""
    size = 0
    with open(path, "wb") as target:
        while chunk := source.read(CHUNK_BYTES):
            size += len(chunk)
            if size > MAX_AUDIO_BYTES:
                break
            target.write(chunk)
    if size > MAX_AUDIO_BYTES:
        path.unlink(missing_ok=True)
        raise AudioTooLargeError("The audio file is too large (max 100 MB)")
    return size


def save_call_audio(
    db: Session, me: User, call_id: int, content_type: str | None, source: BinaryIO
) -> tuple[CallSummary, Path]:
    """Check the upload, store the audio file and create the "processing" summary row.

    source is the uploaded file; it is copied to disk in pieces.
    Returns the summary row and the path of the saved file.
    """
    call = db.get(Call, call_id)
    if call is None:
        raise CallNotFoundError("Call not found")
    if me.id not in (call.caller_id, call.callee_id):
        raise NotInCallError("Only the two people in the call can upload its audio")
    if call.status != COMPLETED:
        raise InvalidAudioError("Only answered calls can have a recording")
    if call.summary is not None:
        raise AudioAlreadyUploadedError("The audio for this call was already uploaded")
    # Browsers record as e.g. "audio/webm;codecs=opus" (sometimes "video/webm")
    if not content_type or not (content_type.startswith("audio/") or content_type.startswith("video/webm")):
        raise InvalidAudioError("The file must be an audio recording")

    # Copy to a temporary ".part" file first: it only gets its real name once
    # everything is checked and the summary row exists.
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    part_path = UPLOAD_DIR / f"call-{call.id}.webm.part"
    if _copy_limited(source, part_path) == 0:
        part_path.unlink(missing_ok=True)
        raise InvalidAudioError("The audio file is empty")

    summary = CallSummary(call_id=call.id, status=PROCESSING)
    db.add(summary)
    try:
        db.commit()
    except IntegrityError:
        # Both people uploaded at the same moment: the unique call_id caught it
        db.rollback()
        part_path.unlink(missing_ok=True)
        raise AudioAlreadyUploadedError("The audio for this call was already uploaded")
    db.refresh(summary)

    path = UPLOAD_DIR / f"call-{call.id}.webm"
    part_path.replace(path)
    return summary, path
