# The recording upload is checked BEFORE it is read (app/services/upload_guard.py),
# and saved to disk in pieces, never fully in memory (app/services/calls.py).
import io
import json

import pytest

from app.services import auth as auth_service
from app.services import calls as calls_service
from app.services.upload_guard import UploadGuardMiddleware, max_body_bytes

UPLOAD = "/calls/1/audio"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeConnection:
    """Plays the server's side of one request, and records what happened."""

    def __init__(self, chunks=(b"",)):
        self.chunks = list(chunks)
        self.reads = 0  # how often the body was asked for
        self.sent = []

    async def receive(self):
        self.reads += 1
        if self.chunks:
            body = self.chunks.pop(0)
            return {"type": "http.request", "body": body, "more_body": bool(self.chunks)}
        return {"type": "http.disconnect"}

    async def send(self, message):
        self.sent.append(message)

    @property
    def status(self):
        return next(m["status"] for m in self.sent if m["type"] == "http.response.start")

    @property
    def detail(self):
        body = b"".join(m.get("body", b"") for m in self.sent if m["type"] == "http.response.body")
        return json.loads(body)["detail"]


def scope(path=UPLOAD, method="POST", cookie=None, content_length=None):
    headers = []
    if cookie:
        headers.append((b"cookie", f"{auth_service.COOKIE_NAME}={cookie}".encode()))
    if content_length is not None:
        headers.append((b"content-length", str(content_length).encode()))
    return {"type": "http", "method": method, "path": path, "headers": headers, "query_string": b""}


class InnerApp:
    """Stands in for FastAPI: reads the whole body, then answers 202."""

    def __init__(self):
        self.called = False
        self.body_size = 0

    async def __call__(self, scope, receive, send):
        self.called = True
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                break
            self.body_size += len(message.get("body", b""))
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 202, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})


def valid_cookie():
    return auth_service.create_access_token(1, 0)


@pytest.mark.anyio
async def test_not_logged_in_is_refused_before_reading(monkeypatch):
    inner, conn = InnerApp(), FakeConnection([b"x" * 1000])

    await UploadGuardMiddleware(inner)(scope(content_length=10**10), conn.receive, conn.send)

    assert conn.status == 401
    assert conn.reads == 0  # not one byte was read
    assert not inner.called


@pytest.mark.anyio
async def test_fake_cookie_is_refused_before_reading():
    inner, conn = InnerApp(), FakeConnection([b"x"])

    await UploadGuardMiddleware(inner)(scope(cookie="not-a-token"), conn.receive, conn.send)

    assert conn.status == 401
    assert conn.reads == 0


@pytest.mark.anyio
async def test_too_large_content_length_is_refused_before_reading():
    inner, conn = InnerApp(), FakeConnection([b"x"])

    big = max_body_bytes() + 1
    await UploadGuardMiddleware(inner)(scope(cookie=valid_cookie(), content_length=big), conn.receive, conn.send)

    assert conn.status == 413
    assert conn.detail == "The audio file is too large (max 100 MB)"
    assert conn.reads == 0
    assert not inner.called


@pytest.mark.anyio
async def test_streamed_upload_is_stopped_at_the_limit(monkeypatch):
    # No Content-Length (or a lying one): the bytes are counted as they arrive
    monkeypatch.setattr(calls_service, "MAX_AUDIO_BYTES", 100)
    limit = max_body_bytes()
    chunks = [b"x" * 50_000] * 10  # 500 KB, more than the (small) limit
    inner, conn = InnerApp(), FakeConnection(chunks)

    await UploadGuardMiddleware(inner)(scope(cookie=valid_cookie()), conn.receive, conn.send)

    assert conn.status == 413
    assert inner.body_size <= limit  # the app never got more than the limit
    assert conn.reads < len(chunks) + 1  # reading stopped early


@pytest.mark.anyio
async def test_normal_upload_passes_through():
    inner, conn = InnerApp(), FakeConnection([b"x" * 1000])

    await UploadGuardMiddleware(inner)(scope(cookie=valid_cookie(), content_length=1000), conn.receive, conn.send)

    assert conn.status == 202
    assert inner.body_size == 1000


@pytest.mark.anyio
@pytest.mark.parametrize("path, method", [("/calls", "GET"), ("/login", "POST"), ("/calls/1/audio", "GET")])
async def test_other_requests_are_untouched(path, method):
    inner, conn = InnerApp(), FakeConnection([b"{}"])

    # No cookie and a huge Content-Length: only the upload route is guarded
    await UploadGuardMiddleware(inner)(scope(path, method, content_length=10**10), conn.receive, conn.send)

    assert inner.called
    assert conn.status == 202


# ---------- Through the real app ----------


def test_real_app_refuses_unauthenticated_upload(client):
    response = client.post(UPLOAD, files={"audio": ("call.webm", b"x" * 100, "audio/webm")})

    assert response.status_code == 401


def test_real_app_huge_content_length_413(make_user):
    alice = make_user("Alice")

    response = alice.client.post(
        UPLOAD,
        content=b"x",
        headers={"content-type": "multipart/form-data; boundary=x", "content-length": str(10**10)},
    )

    assert response.status_code == 413


# ---------- Saving in pieces (the service) ----------


def test_copy_in_pieces_stops_at_the_limit_and_deletes_the_part_file(tmp_path, monkeypatch):
    monkeypatch.setattr(calls_service, "MAX_AUDIO_BYTES", 10)
    monkeypatch.setattr(calls_service, "CHUNK_BYTES", 4)  # tiny pieces
    part = tmp_path / "call-1.webm.part"

    with pytest.raises(calls_service.AudioTooLargeError):
        calls_service._copy_limited(io.BytesIO(b"x" * 11), part)

    assert not part.exists()  # nothing half-written is left behind


def test_copy_in_pieces_writes_the_whole_file(tmp_path, monkeypatch):
    monkeypatch.setattr(calls_service, "CHUNK_BYTES", 4)
    part = tmp_path / "call-1.webm.part"

    size = calls_service._copy_limited(io.BytesIO(b"0123456789"), part)

    assert size == 10
    assert part.read_bytes() == b"0123456789"
