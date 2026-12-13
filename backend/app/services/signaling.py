# Call signaling: who is online, which calls are ringing/active, and passing
# call messages between the two people in a call.
#
# Everything here lives in memory, so it only works with ONE server process
# (fine for `uvicorn --reload`; several workers would each have their own copy).
#
# Messages are JSON objects with a "type". Browser -> server:
#   call_request {to, call_type}   call_accept {call_id}   call_reject {call_id}
#   hang_up {call_id}              offer / answer / ice_candidate {call_id, data}
#   media_state {call_id, data: {camera_off, muted}}  (my camera/mic just changed)
# Server -> browser:
#   call_ringing, incoming_call, call_accepted, call_rejected, call_missed,
#   call_ended {call_id, record_id}, call_failed {message}, offer / answer / ice_candidate,
#   media_state, error
# record_id = the id of the saved row in the calls table (the browser uploads the audio there)
#
# All of this runs on the server's ONE event loop (async code). Database work is
# blocking, so it always runs in a worker thread (run_in_threadpool): otherwise a
# slow database would make every other request (sign-up, login...) wait too.
import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from fastapi import WebSocket
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models.call import AUDIO, COMPLETED, MISSED, REJECTED, VIDEO
from app.models.user import User
from app.schemas.calls import MediaState
from app.services import calls as calls_service
from app.services import friends as friends_service

# How long a call may ring before it counts as "No answer". Tests make this tiny.
CALL_TIMEOUT_SECONDS = 20.0

# The WebRTC setup messages are simply passed on to the other person
WEBRTC_MESSAGES = {"offer", "answer", "ice_candidate"}

SessionFactory = Callable[[], Session]


# ---------- Database work (blocking: always called through run_in_threadpool) ----------


def _names_if_friends(session_factory: SessionFactory, user_id: int, friend_id: int) -> tuple[str, str] | None:
    """(my name, friend's name) if both users exist and are friends, otherwise None."""
    with session_factory() as db:
        me = db.get(User, user_id)
        friend = db.get(User, friend_id)
        # Only friends can call each other (checked here on the backend)
        if me is None or friend is None or not friends_service.are_friends(db, user_id, friend_id):
            return None
        return me.name, friend.name


@dataclass
class ActiveCall:
    """A call that is ringing (answered_at is None) or in progress."""

    id: str
    caller_id: int
    caller_name: str
    callee_id: int
    callee_name: str
    call_type: str
    started_at: datetime
    session_factory: SessionFactory  # to save the call record when it ends
    answered_at: datetime | None = None
    timeout_task: asyncio.Task | None = None

    def other(self, user_id: int) -> int:
        return self.callee_id if user_id == self.caller_id else self.caller_id


class SignalingHub:
    def __init__(self):
        self.connections: dict[int, WebSocket] = {}  # online users: user id -> socket
        self.calls: dict[str, ActiveCall] = {}  # call id -> call
        self.user_call: dict[int, str] = {}  # user id -> id of the call they're in

    # ---------- Online users ----------

    def is_online(self, user_id: int) -> bool:
        return user_id in self.connections

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        old = self.connections.get(user_id)
        if old is not None:
            # Only one connection per user: the newest tab wins.
            await self.disconnect(user_id, old)
            try:
                await old.close(code=4000, reason="Connected in another tab")
            except Exception:
                pass  # it may already be closed
        self.connections[user_id] = websocket

    async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        if self.connections.get(user_id) is not websocket:
            return  # an old, already-replaced connection: nothing to do
        del self.connections[user_id]
        # Going offline ends your call (ringing → missed, active → completed)
        call = self._call_of(user_id)
        if call is not None:
            record_id = await self._finish(call, COMPLETED if call.answered_at else MISSED)
            await self.send(call.other(user_id), {"type": "call_ended", "call_id": call.id, "record_id": record_id})

    async def close_user(self, user_id: int, reason: str) -> None:
        """Close the user's open connection (after logout or a password change).

        It is marked offline FIRST (and any call is ended, like a disconnect), then
        closed with code 4001, so the browser knows it was closed on purpose.
        """
        websocket = self.connections.get(user_id)
        if websocket is None:
            return
        await self.disconnect(user_id, websocket)
        try:
            await websocket.close(code=4001, reason=reason)
        except Exception:
            pass  # it may already be closed

    async def send(self, user_id: int, message: dict) -> None:
        websocket = self.connections.get(user_id)
        if websocket is None:
            return
        try:
            await websocket.send_json(message)
        except Exception:
            pass  # the connection just closed; disconnect() will clean up

    # ---------- Incoming messages ----------

    async def handle(self, user_id: int, message: dict, session_factory: SessionFactory) -> None:
        kind = message.get("type")
        if kind == "call_request":
            await self._call_request(user_id, message, session_factory)
        elif kind == "call_accept":
            await self._call_accept(user_id, message)
        elif kind == "call_reject":
            await self._call_reject(user_id, message)
        elif kind == "hang_up":
            await self._hang_up(user_id, message)
        elif kind in WEBRTC_MESSAGES:
            await self._forward(user_id, message)
        elif kind == "media_state":
            await self._media_state(user_id, message)
        else:
            await self.send(user_id, {"type": "error", "message": "Unknown message type"})

    async def _call_request(self, user_id: int, message: dict, session_factory: SessionFactory) -> None:
        to = message.get("to")
        call_type = message.get("call_type")
        if not isinstance(to, int) or call_type not in (VIDEO, AUDIO):
            await self._fail(user_id, "Invalid call request")
            return
        if user_id in self.user_call:
            await self._fail(user_id, "You are already in a call")
            return

        names = await run_in_threadpool(_names_if_friends, session_factory, user_id, to)
        if names is None:
            await self._fail(user_id, "You can only call friends")
            return
        my_name, friend_name = names
        # While we waited for the database, other messages were handled: someone
        # may have called me in the meantime. Check again.
        if user_id in self.user_call:
            await self._fail(user_id, "You are already in a call")
            return

        call = ActiveCall(
            id=uuid.uuid4().hex,  # random, hard-to-guess id
            caller_id=user_id,
            caller_name=my_name,
            callee_id=to,
            callee_name=friend_name,
            call_type=call_type,
            started_at=calls_service.utc_now(),
            session_factory=session_factory,
        )

        if not self.is_online(to):
            # Never ring forever: tell the caller right away, and save it as missed
            await self._fail(user_id, f"{friend_name} is offline")
            await self._save(call, MISSED)
            return
        if to in self.user_call:
            await self._fail(user_id, f"{friend_name} is in another call")
            return

        self.calls[call.id] = call
        self.user_call[user_id] = call.id
        self.user_call[to] = call.id
        await self.send(
            user_id,
            {"type": "call_ringing", "call_id": call.id, "call_type": call_type, "to": {"id": to, "name": friend_name}},
        )
        await self.send(
            to,
            {"type": "incoming_call", "call_id": call.id, "call_type": call_type, "from": {"id": user_id, "name": my_name}},
        )
        # Start the "No answer" timer
        call.timeout_task = asyncio.create_task(self._ring_timeout(call.id))

    async def _call_accept(self, user_id: int, message: dict) -> None:
        call = await self._get_call(user_id, message)
        if call is None:
            return
        if user_id != call.callee_id or call.answered_at is not None:
            await self.send(user_id, {"type": "error", "message": "You can't accept this call"})
            return
        call.answered_at = calls_service.utc_now()
        self._stop_timer(call)
        await self.send(call.caller_id, {"type": "call_accepted", "call_id": call.id})

    async def _call_reject(self, user_id: int, message: dict) -> None:
        call = await self._get_call(user_id, message)
        if call is None:
            return
        if user_id != call.callee_id or call.answered_at is not None:
            await self.send(user_id, {"type": "error", "message": "You can't reject this call"})
            return
        await self._finish(call, REJECTED)
        await self.send(
            call.caller_id,
            {"type": "call_rejected", "call_id": call.id, "message": f"{call.callee_name} declined the call"},
        )

    async def _hang_up(self, user_id: int, message: dict) -> None:
        call = await self._get_call(user_id, message)
        if call is None:
            return
        # Hanging up before the other person answered = the caller cancelled = missed
        record_id = await self._finish(call, COMPLETED if call.answered_at else MISSED)
        ended = {"type": "call_ended", "call_id": call.id, "record_id": record_id}
        await self.send(call.caller_id, ended)
        await self.send(call.callee_id, ended)

    async def _forward(self, user_id: int, message: dict) -> None:
        """Pass a WebRTC setup message (offer/answer/ICE candidate) to the other person."""
        call = await self._answered_call(user_id, message)
        if call is None:
            return
        await self.send(
            call.other(user_id),
            {"type": message["type"], "call_id": call.id, "data": message.get("data")},
        )

    async def _media_state(self, user_id: int, message: dict) -> None:
        """Tell the other person that my camera or mic was turned on/off.

        (track.enabled = false still sends black video, so their browser can't
        tell "camera off" apart from a dark room by itself.)
        """
        call = await self._answered_call(user_id, message)
        if call is None:
            return
        try:
            state = MediaState.model_validate(message.get("data"))
        except ValidationError:
            await self.send(user_id, {"type": "error", "message": "Invalid media state"})
            return
        # Only the two checked values are passed on
        await self.send(
            call.other(user_id),
            {"type": "media_state", "call_id": call.id, "data": state.model_dump()},
        )

    # ---------- Helpers ----------

    async def _fail(self, user_id: int, text: str) -> None:
        await self.send(user_id, {"type": "call_failed", "message": text})

    async def _answered_call(self, user_id: int, message: dict) -> ActiveCall | None:
        """Like _get_call, but the call must also be answered already."""
        call = await self._get_call(user_id, message)
        if call is not None and call.answered_at is None:
            await self.send(user_id, {"type": "error", "message": "The call was not accepted yet"})
            return None
        return call

    async def _get_call(self, user_id: int, message: dict) -> ActiveCall | None:
        """The call named in the message, only if this user is in it."""
        call = self.calls.get(message.get("call_id"))
        if call is None or user_id not in (call.caller_id, call.callee_id):
            await self.send(user_id, {"type": "error", "message": "Call not found"})
            return None
        return call

    def _call_of(self, user_id: int) -> ActiveCall | None:
        call_id = self.user_call.get(user_id)
        return self.calls.get(call_id) if call_id else None

    async def _ring_timeout(self, call_id: str) -> None:
        await asyncio.sleep(CALL_TIMEOUT_SECONDS)
        call = self.calls.get(call_id)
        if call is None or call.answered_at is not None:
            return  # answered, rejected or cancelled in the meantime
        call.timeout_task = None  # this task is finishing; don't cancel itself
        record_id = await self._finish(call, MISSED)
        await self.send(call.caller_id, {"type": "call_missed", "call_id": call.id, "message": "No answer"})
        await self.send(call.callee_id, {"type": "call_ended", "call_id": call.id, "record_id": record_id})

    def _stop_timer(self, call: ActiveCall) -> None:
        task, call.timeout_task = call.timeout_task, None
        if task is not None and not task.done():
            task.cancel()  # stop the "No answer" timer

    async def _finish(self, call: ActiveCall, status: str) -> int:
        """Forget the call and save its record. Returns the record's id."""
        # Forget it FIRST (no waiting before this), so a second hang-up or the
        # timer can't finish the same call twice while the record is being saved
        self._stop_timer(call)
        self.calls.pop(call.id, None)
        for user_id in (call.caller_id, call.callee_id):
            if self.user_call.get(user_id) == call.id:
                del self.user_call[user_id]
        return await self._save(call, status)

    async def _save(self, call: ActiveCall, status: str) -> int:
        """Save the call record (in a worker thread). Returns its id."""
        ended_at = calls_service.utc_now()  # the moment it ended, not when the save runs
        return await run_in_threadpool(_save_call_record, call, status, ended_at)



def _save_call_record(call: ActiveCall, status: str, ended_at: datetime) -> int:
    """Write the finished call to the calls table (blocking: runs in a worker thread)."""
    with call.session_factory() as db:
        record = calls_service.save_call(
            db,
            caller_id=call.caller_id,
            callee_id=call.callee_id,
            call_type=call.call_type,
            status=status,
            started_at=call.started_at,
            answered_at=call.answered_at,
            ended_at=ended_at,
        )
        return record.id


# The one hub shared by all WebSocket connections
hub = SignalingHub()
