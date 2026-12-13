# Protects the recording upload (POST /calls/{id}/audio) BEFORE FastAPI reads it.
#
# FastAPI reads the whole uploaded file before the endpoint (and its login check)
# runs. Without this guard, anyone, even without logging in, could send many
# gigabytes and fill the server's disk. This ASGI middleware runs first:
#   1. no valid login cookie            → 401 at once (nothing is read)
#   2. Content-Length over the limit    → 413 at once (nothing is read)
#   3. no Content-Length (streamed)     → the bytes are counted while they arrive,
#                                         and the reply becomes 413 once over the limit
import re

from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.services import auth as auth_service
from app.services import calls as calls_service

UPLOAD_PATH = re.compile(r"^/calls/\d+/audio/?$")
# The multipart form adds a little text around the file (field name, file name...)
FORM_OVERHEAD_BYTES = 64 * 1024


def max_body_bytes() -> int:
    # Read every time (not once), so tests can make the limit small
    return calls_service.MAX_AUDIO_BYTES + FORM_OVERHEAD_BYTES


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


class UploadGuardMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        is_upload = scope["type"] == "http" and scope["method"] == "POST" and UPLOAD_PATH.match(scope["path"])
        if not is_upload:
            await self.app(scope, receive, send)  # every other request: untouched
            return

        connection = HTTPConnection(scope)
        # 1. Logged in? (Signature + expiry only: the endpoint does the full check.)
        token = connection.cookies.get(auth_service.COOKIE_NAME)
        if auth_service.user_id_from_access_token(token) is None:
            await _error(401, "Not authenticated")(scope, receive, send)
            return

        # 2. The size the client announces
        limit = max_body_bytes()
        declared = connection.headers.get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _error(413, "The audio file is too large (max 100 MB)")(scope, receive, send)
            return

        # 3. Count the bytes that really arrive (Content-Length can be missing or wrong)
        received = 0
        too_large = False
        response_started = False

        async def counting_receive() -> Message:
            nonlocal received, too_large
            if too_large:
                return {"type": "http.disconnect"}  # stop giving the app any more data
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    too_large = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if too_large:
                # Replace whatever the app answers (it saw a cut-off upload) with 413
                if not response_started and message["type"] == "http.response.start":
                    response_started = True
                    await _error(413, "The audio file is too large (max 100 MB)")(scope, receive, send)
                return
            response_started = response_started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not too_large:
                raise
        if too_large and not response_started:
            await _error(413, "The audio file is too large (max 100 MB)")(scope, receive, send)
