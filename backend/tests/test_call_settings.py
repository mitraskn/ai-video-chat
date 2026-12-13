# The ringing time lives in one place: CALL_TIMEOUT_SECONDS in signaling.py.
# (test_calls.py shortens it for speed, so the real value is checked here.)
from app.services import signaling


def test_call_rings_for_20_seconds():
    assert signaling.CALL_TIMEOUT_SECONDS == 20
