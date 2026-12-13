# Shape of the call history data we send back.
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, StrictBool, field_validator

from app.schemas.friends import PublicUser


class CallOut(BaseModel):
    """One call in my history, seen from MY side."""

    id: int
    other_user: PublicUser  # the person I called / who called me
    direction: Literal["outgoing", "incoming"]  # did I call, or was I called?
    call_type: Literal["video", "audio"]
    status: Literal["completed", "rejected", "missed"]
    started_at: datetime
    ended_at: datetime
    duration_seconds: int
    # AI summary: both None when no audio was uploaded for this call
    summary_status: Literal["processing", "done", "failed"] | None
    summary: str | None

    @field_validator("started_at", "ended_at")
    @classmethod
    def mark_as_utc(cls, value: datetime) -> datetime:
        # MySQL stores times without a timezone; ours are UTC. Adding the timezone
        # makes the JSON end in "+00:00", so browsers convert it to local time correctly.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class AudioUploadOut(BaseModel):
    """Reply to an audio upload: the summary is now being made."""

    call_id: int
    summary_status: Literal["processing"]


class MediaState(BaseModel):
    """WebSocket media_state data: is my camera off / my mic muted?

    StrictBool: only real true/false is accepted (not "yes" or 1), and any
    other fields are dropped, so nothing else can be smuggled to the friend.
    """

    camera_off: StrictBool
    muted: StrictBool
