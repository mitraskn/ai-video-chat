# The WebSocket route used for calls: /ws
import json
from datetime import datetime, timezone

import anyio
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from app.database import get_session_factory
from app.services import auth as auth_service
from app.services import signaling
from app.services.email import get_setting

router = APIRouter(tags=["calls"])


def _logged_in_user(session_factory, token: str | None) -> tuple[int, datetime] | None:
    """(user id, when the token expires) for a valid login token, otherwise None.

    The same check as normal requests: valid, not expired, user exists, and not
    ended by logout / a password change. A normal (blocking) database call: the
    async route below runs it in a worker thread.
    """
    access = auth_service.read_access_token(token)
    if access is None:
        return None
    with session_factory() as db:
        user = auth_service.user_for_access_token(db, token)
        return (user.id, access.expires_at) if user is not None else None


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, session_factory=Depends(get_session_factory)):
    # CORS does NOT protect WebSockets: any website could open a socket to us and the
    # browser would send our login cookie along. So only accept our own frontend.
    # (Non-browser clients send no Origin, but they don't have the user's cookie either.)
    origin = websocket.headers.get("origin")
    if origin is not None and origin != get_setting("FRONTEND_URL"):
        await websocket.close(code=1008)  # 1008 = policy violation
        return

    # Logged-in users only: read the same cookie as the normal API
    token = websocket.cookies.get(auth_service.COOKIE_NAME)
    # This route is async: it runs on the server's ONE event loop. Waiting for the
    # database right here would make EVERY other request wait too, so the
    # database work runs in a worker thread instead.
    login = await run_in_threadpool(_logged_in_user, session_factory, token)
    if login is None:
        # Closing before accept() refuses the connection
        await websocket.close(code=1008)
        return

    user_id, expires_at = login

    await websocket.accept()
    await signaling.hub.connect(user_id, websocket)
    try:
        # The connection may live only as long as the login token: when the token
        # expires, the loop below is stopped and the socket is closed.
        seconds_left = (expires_at - datetime.now(timezone.utc)).total_seconds()
        with anyio.move_on_after(max(0.0, seconds_left)) as login_timer:
            while True:
                text = await websocket.receive_text()
                try:
                    message = json.loads(text)
                except ValueError:
                    message = None
                if not isinstance(message, dict):
                    await websocket.send_json({"type": "error", "message": "Messages must be JSON objects"})
                    continue
                await signaling.hub.handle(user_id, message, session_factory)
        if login_timer.cancelled_caught:
            await websocket.close(code=4001, reason="Login expired")
    except WebSocketDisconnect:
        pass  # the browser closed the connection (tab closed, logged out, ...)
    finally:
        # Always runs: mark offline and end any call this user was in.
        # shield=True: even if this handler is being cancelled (server stopping,
        # test client closing the socket), finish saving the call and telling the
        # other person. Saving now waits for a worker thread, and without the
        # shield a cancellation would stop the clean-up halfway.
        with anyio.CancelScope(shield=True):
            await signaling.hub.disconnect(user_id, websocket)
