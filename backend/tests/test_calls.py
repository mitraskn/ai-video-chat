# Tests for calls: the /ws WebSocket (signaling) and GET /calls (history).
# Each user has their own TestClient (own login cookie) and opens their own socket.
import threading
import time
from datetime import datetime, timedelta

import anyio
import pytest
from starlette.websockets import WebSocketDisconnect

from app.database import get_session_factory
from app.main import app
from app.models.call import Call
from app.models.friend_request import ACCEPTED, FriendRequest
from app.models.user import User
from app.services import calls as calls_service
from app.services import signaling


@pytest.fixture(autouse=True)
def fresh_hub(monkeypatch):
    """Every test starts with nobody online, and a short "No answer" timer."""
    monkeypatch.setattr(signaling, "hub", signaling.SignalingHub())
    monkeypatch.setattr(signaling, "CALL_TIMEOUT_SECONDS", 0.2)


def befriend(a, b):
    request_id = a.client.post("/friend-requests", json={"receiver_id": b.id}).json()["id"]
    b.client.post(f"/friend-requests/{request_id}/accept")


def connect(user):
    """Open the user's WebSocket (use it in a "with" block)."""
    return user.client.websocket_connect("/ws")


def call(ws, to, call_type="video"):
    ws.send_json({"type": "call_request", "to": to.id, "call_type": call_type})


def saved_calls(db_session):
    db_session.expire_all()  # see rows written by the WebSocket's own sessions
    return db_session.query(Call).all()


def ended(call_id, db_session):
    """The call_ended message we expect: it names the saved call record."""
    db_session.expire_all()
    record = db_session.query(Call).order_by(Call.id.desc()).first()
    return {"type": "call_ended", "call_id": call_id, "record_id": record.id}


def start_call(ws_a, ws_b, bob):
    """A calls B; returns the call id after both got their ringing message."""
    call(ws_a, bob)
    ringing = ws_a.receive_json()
    assert ringing["type"] == "call_ringing"
    incoming = ws_b.receive_json()
    assert incoming["type"] == "incoming_call"
    return ringing["call_id"]


# ---------- Connecting ----------


def test_not_logged_in_is_refused(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws"):
            pass


def test_fake_cookie_is_refused(client):
    client.cookies.set("access_token", "not-a-real-token")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws"):
            pass


def test_wrong_origin_is_refused(make_user):
    alice = make_user("Alice")
    with pytest.raises(WebSocketDisconnect):
        with alice.client.websocket_connect("/ws", headers={"origin": "http://evil.test"}):
            pass


def test_frontend_origin_is_allowed(make_user):
    alice = make_user("Alice")
    with alice.client.websocket_connect("/ws", headers={"origin": "http://frontend.test"}):
        assert signaling.hub.is_online(alice.id)


def test_user_is_online_while_connected(make_user):
    alice = make_user("Alice")
    with connect(alice):
        assert signaling.hub.is_online(alice.id)
    assert not signaling.hub.is_online(alice.id)


def test_second_tab_replaces_first(make_user):
    alice = make_user("Alice")
    with connect(alice) as first:
        with connect(alice):
            # The older connection gets closed by the server
            with pytest.raises(WebSocketDisconnect):
                first.receive_json()
            assert signaling.hub.is_online(alice.id)


def test_bad_messages_get_an_error(make_user):
    alice = make_user("Alice")
    with connect(alice) as ws:
        ws.send_text("this is not json")
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "dance"})
        assert ws.receive_json() == {"type": "error", "message": "Unknown message type"}


# ---------- A full call: forwarded messages + completed record ----------


def test_full_call_forwards_messages_and_saves_record(make_user, db_session, monkeypatch):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)

    # Fake clock: requested at 12:00:00, answered at 12:00:05, ended at 12:01:05
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    times = iter([t0, t0 + timedelta(seconds=5), t0 + timedelta(seconds=65)])
    monkeypatch.setattr(calls_service, "utc_now", lambda: next(times))

    with connect(alice) as ws_a, connect(bob) as ws_b:
        call(ws_a, bob, "video")
        ringing = ws_a.receive_json()
        call_id = ringing["call_id"]
        assert ringing == {"type": "call_ringing", "call_id": call_id, "call_type": "video", "to": {"id": bob.id, "name": "Bob"}}
        assert ws_b.receive_json() == {
            "type": "incoming_call",
            "call_id": call_id,
            "call_type": "video",
            "from": {"id": alice.id, "name": "Alice"},
        }

        ws_b.send_json({"type": "call_accept", "call_id": call_id})
        assert ws_a.receive_json() == {"type": "call_accepted", "call_id": call_id}

        # WebRTC setup messages are passed to the other person unchanged
        ws_a.send_json({"type": "offer", "call_id": call_id, "data": {"sdp": "offer-sdp"}})
        assert ws_b.receive_json() == {"type": "offer", "call_id": call_id, "data": {"sdp": "offer-sdp"}}
        ws_b.send_json({"type": "answer", "call_id": call_id, "data": {"sdp": "answer-sdp"}})
        assert ws_a.receive_json() == {"type": "answer", "call_id": call_id, "data": {"sdp": "answer-sdp"}}
        ws_a.send_json({"type": "ice_candidate", "call_id": call_id, "data": {"candidate": "a1"}})
        assert ws_b.receive_json()["data"] == {"candidate": "a1"}
        ws_b.send_json({"type": "ice_candidate", "call_id": call_id, "data": {"candidate": "b1"}})
        assert ws_a.receive_json()["data"] == {"candidate": "b1"}

        # A hangs up: both are told the call ended
        ws_a.send_json({"type": "hang_up", "call_id": call_id})
        assert ws_a.receive_json() == ended(call_id, db_session)
        assert ws_b.receive_json() == ended(call_id, db_session)

    [record] = saved_calls(db_session)
    assert record.caller_id == alice.id and record.callee_id == bob.id
    assert record.call_type == "video"
    assert record.status == "completed"
    assert record.started_at == t0
    assert record.ended_at == t0 + timedelta(seconds=65)
    assert record.duration_seconds == 60  # from accept to hang up


def test_callee_can_hang_up_too(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)
        ws_b.send_json({"type": "call_accept", "call_id": call_id})
        ws_a.receive_json()  # call_accepted

        ws_b.send_json({"type": "hang_up", "call_id": call_id})
        assert ws_a.receive_json()["type"] == "call_ended"

    assert saved_calls(db_session)[0].status == "completed"


# ---------- Who can call ----------


def test_non_friends_cannot_call(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")  # not friends
    with connect(alice) as ws_a, connect(bob):
        call(ws_a, bob)
        assert ws_a.receive_json() == {"type": "call_failed", "message": "You can only call friends"}
    assert saved_calls(db_session) == []


def test_pending_request_is_not_enough_to_call(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    alice.client.post("/friend-requests", json={"receiver_id": bob.id})  # not accepted
    with connect(alice) as ws_a:
        call(ws_a, bob)
        assert ws_a.receive_json()["message"] == "You can only call friends"


def test_unknown_user_cannot_be_called(make_user):
    alice = make_user("Alice")
    with connect(alice) as ws_a:
        ws_a.send_json({"type": "call_request", "to": 9999, "call_type": "video"})
        assert ws_a.receive_json()["message"] == "You can only call friends"


def test_invalid_call_request(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a:
        ws_a.send_json({"type": "call_request", "to": bob.id, "call_type": "hologram"})
        assert ws_a.receive_json() == {"type": "call_failed", "message": "Invalid call request"}


def test_friend_offline(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a:  # Bob is not connected
        call(ws_a, bob, "audio")
        assert ws_a.receive_json() == {"type": "call_failed", "message": "Bob is offline"}

    [record] = saved_calls(db_session)
    assert record.status == "missed"
    assert record.call_type == "audio"


def test_friend_busy(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    befriend(alice, bob)
    befriend(carol, bob)
    befriend(alice, carol)
    with connect(alice) as ws_a, connect(bob) as ws_b, connect(carol) as ws_c:
        start_call(ws_a, ws_b, bob)

        call(ws_c, bob)  # Bob's phone is already ringing
        assert ws_c.receive_json() == {"type": "call_failed", "message": "Bob is in another call"}

        call(ws_a, carol)  # Alice is already in a call
        assert ws_a.receive_json() == {"type": "call_failed", "message": "You are already in a call"}


# ---------- Reject, no answer, cancel, disconnect ----------


def test_reject(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)

        ws_b.send_json({"type": "call_reject", "call_id": call_id})

        assert ws_a.receive_json() == {
            "type": "call_rejected",
            "call_id": call_id,
            "message": "Bob declined the call",
        }
    [record] = saved_calls(db_session)
    assert record.status == "rejected"
    assert record.duration_seconds == 0


def test_only_callee_can_accept_or_reject(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)

        ws_a.send_json({"type": "call_accept", "call_id": call_id})
        assert ws_a.receive_json() == {"type": "error", "message": "You can't accept this call"}
        ws_a.send_json({"type": "call_reject", "call_id": call_id})
        assert ws_a.receive_json() == {"type": "error", "message": "You can't reject this call"}


def test_no_answer(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)

        # Nobody answers: after the (shortened) timeout both sides are told
        assert ws_a.receive_json() == {"type": "call_missed", "call_id": call_id, "message": "No answer"}
        assert ws_b.receive_json() == ended(call_id, db_session)

    assert saved_calls(db_session)[0].status == "missed"


def test_caller_cancels_while_ringing(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)

        ws_a.send_json({"type": "hang_up", "call_id": call_id})
        assert ws_b.receive_json() == ended(call_id, db_session)  # popup closes

    assert saved_calls(db_session)[0].status == "missed"


def test_disconnect_ends_the_call(make_user, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a:
        with connect(bob) as ws_b:
            call_id = start_call(ws_a, ws_b, bob)
            ws_b.send_json({"type": "call_accept", "call_id": call_id})
            ws_a.receive_json()  # call_accepted
        # Bob's tab closed in the middle of the call
        assert ws_a.receive_json() == ended(call_id, db_session)

    assert saved_calls(db_session)[0].status == "completed"


# ---------- Messages for someone else's call ----------


def test_outsider_cannot_send_into_a_call(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b, connect(carol) as ws_c:
        call_id = start_call(ws_a, ws_b, bob)
        ws_b.send_json({"type": "call_accept", "call_id": call_id})
        ws_a.receive_json()

        for kind in ("offer", "hang_up", "call_accept"):
            ws_c.send_json({"type": kind, "call_id": call_id, "data": {}})
            assert ws_c.receive_json() == {"type": "error", "message": "Call not found"}

        # The call is still going: Alice's offer still reaches Bob
        ws_a.send_json({"type": "offer", "call_id": call_id, "data": {"sdp": "x"}})
        assert ws_b.receive_json()["type"] == "offer"


def test_webrtc_messages_need_an_accepted_call(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)

        ws_a.send_json({"type": "offer", "call_id": call_id, "data": {}})
        assert ws_a.receive_json() == {"type": "error", "message": "The call was not accepted yet"}


# ---------- media_state (camera / mic on or off) ----------


def accepted_call(ws_a, ws_b, bob):
    """A calls B and B accepts; returns the call id."""
    call_id = start_call(ws_a, ws_b, bob)
    ws_b.send_json({"type": "call_accept", "call_id": call_id})
    assert ws_a.receive_json()["type"] == "call_accepted"
    return call_id


def test_media_state_reaches_the_other_person(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = accepted_call(ws_a, ws_b, bob)

        ws_a.send_json({"type": "media_state", "call_id": call_id, "data": {"camera_off": True, "muted": False}})
        assert ws_b.receive_json() == {
            "type": "media_state",
            "call_id": call_id,
            "data": {"camera_off": True, "muted": False},
        }

        # And the other way round
        ws_b.send_json({"type": "media_state", "call_id": call_id, "data": {"camera_off": False, "muted": True}})
        assert ws_a.receive_json()["data"] == {"camera_off": False, "muted": True}


def test_media_state_extra_fields_are_dropped(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = accepted_call(ws_a, ws_b, bob)

        data = {"camera_off": False, "muted": False, "something": "extra"}
        ws_a.send_json({"type": "media_state", "call_id": call_id, "data": data})
        assert ws_b.receive_json()["data"] == {"camera_off": False, "muted": False}


@pytest.mark.parametrize(
    "data",
    [None, {}, {"camera_off": True}, {"camera_off": "yes", "muted": False}, {"camera_off": 1, "muted": 0}],
)
def test_invalid_media_state_is_refused(make_user, data):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = accepted_call(ws_a, ws_b, bob)

        ws_a.send_json({"type": "media_state", "call_id": call_id, "data": data})
        assert ws_a.receive_json() == {"type": "error", "message": "Invalid media state"}


def test_media_state_needs_an_accepted_call(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)  # still ringing

        ws_a.send_json({"type": "media_state", "call_id": call_id, "data": {"camera_off": True, "muted": True}})
        assert ws_a.receive_json() == {"type": "error", "message": "The call was not accepted yet"}


def test_outsider_cannot_send_media_state(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b, connect(carol) as ws_c:
        call_id = accepted_call(ws_a, ws_b, bob)

        ws_c.send_json({"type": "media_state", "call_id": call_id, "data": {"camera_off": True, "muted": True}})
        assert ws_c.receive_json() == {"type": "error", "message": "Call not found"}


# ---------- GET /calls ----------


def test_call_history(make_user):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    befriend(alice, bob)
    with connect(alice) as ws_a, connect(bob) as ws_b:
        call_id = start_call(ws_a, ws_b, bob)
        ws_b.send_json({"type": "call_reject", "call_id": call_id})
        ws_a.receive_json()

    [mine] = alice.client.get("/calls").json()
    assert mine["direction"] == "outgoing"
    assert mine["other_user"] == {"id": bob.id, "name": "Bob", "email": "bob@example.com"}
    assert mine["status"] == "rejected"
    assert mine["call_type"] == "video"
    assert mine["started_at"].endswith("+00:00") or mine["started_at"].endswith("Z")  # marked as UTC

    [theirs] = bob.client.get("/calls").json()
    assert theirs["direction"] == "incoming"
    assert theirs["other_user"]["name"] == "Alice"

    assert carol.client.get("/calls").json() == []  # not her call


def test_call_history_newest_first(make_user):
    alice, bob = make_user("Alice"), make_user("Bob")
    befriend(alice, bob)
    with connect(alice) as ws_a:  # Bob offline → two quick missed calls
        call(ws_a, bob, "video")
        ws_a.receive_json()
        call(ws_a, bob, "audio")
        ws_a.receive_json()

    history = alice.client.get("/calls").json()
    assert [c["call_type"] for c in history] == ["audio", "video"]


def test_call_history_not_logged_in(client):
    assert client.get("/calls").status_code == 401


# ---------- A slow database must not freeze the whole server ----------
# The WebSocket code is async: it runs on the server's ONE event loop. If it
# waited for the database right there, every other request (sign-up, login,
# /health...) would wait too. These tests make the database slow on purpose.

SLOW_DB_SECONDS = 1.0


def slow_session_factory(real_factory):
    """Like the normal session factory, but every new session takes 1 second
    (like waiting for a free database connection when all are busy)."""

    def factory():
        time.sleep(SLOW_DB_SECONDS)
        return real_factory()

    return factory


@pytest.fixture
def anyio_backend():
    return "asyncio"  # run the async test below with asyncio (like uvicorn)


@pytest.mark.anyio
async def test_slow_database_does_not_freeze_call_requests(client, db_session):
    # (client: sets up the test database for the app; not used directly)
    # Two friends, made directly in the test database
    alice = User(name="Alice", email="alice@example.com", password_hash="x", is_verified=True)
    bob = User(name="Bob", email="bob@example.com", password_hash="x", is_verified=True)
    db_session.add_all([alice, bob])
    db_session.commit()
    db_session.add(FriendRequest(sender_id=alice.id, receiver_id=bob.id, status=ACCEPTED))
    db_session.commit()

    hub = signaling.SignalingHub()
    real_factory = app.dependency_overrides[get_session_factory]()  # the test database
    slow = slow_session_factory(real_factory)

    # A "heartbeat" ticks every 10 ms on the same event loop and remembers its
    # longest pause. If the call request blocks the loop, the heartbeat stops too.
    pauses = []
    last_tick = [time.perf_counter()]  # in a list so heartbeat() can change it
    finished = False

    async def heartbeat():
        while not finished:
            await anyio.sleep(0.01)
            now = time.perf_counter()
            pauses.append(now - last_tick[0])
            last_tick[0] = now

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(heartbeat)
        # Bob is offline: friend check (slow DB) + saving the missed call (slow DB again)
        await hub.handle(alice.id, {"type": "call_request", "to": bob.id, "call_type": "video"}, slow)
        # Also count the time since the last tick (if the loop was frozen the
        # whole time, the heartbeat never got to tick at all)
        pauses.append(time.perf_counter() - last_tick[0])
        finished = True

    assert max(pauses) < 0.3, f"the event loop was frozen for {max(pauses):.2f} s"
    # ...and the work itself was still done: the missed call was saved
    db_session.expire_all()
    [record] = db_session.query(Call).all()
    assert record.status == "missed"


def test_slow_database_on_connect_does_not_freeze_other_requests(client, make_user):
    alice = make_user("Alice")
    real_factory = app.dependency_overrides[get_session_factory]()
    app.dependency_overrides[get_session_factory] = lambda: slow_session_factory(real_factory)

    # Alice's socket connects in another thread; looking her up takes 1 second
    def open_socket():
        with connect(alice):
            pass

    socket_thread = threading.Thread(target=open_socket)
    socket_thread.start()
    time.sleep(0.2)  # the socket is now waiting for the slow database

    # Meanwhile another request to the same server must still answer quickly
    started = time.perf_counter()
    response = client.get("/health")
    waited = time.perf_counter() - started
    socket_thread.join()

    assert response.status_code == 200
    assert waited < 0.5, f"/health had to wait {waited:.2f} s for the WebSocket's database call"

