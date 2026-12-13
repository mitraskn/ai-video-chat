# Tests for the call audio upload and the AI summary pipeline.
# Whisper and Ollama are ALWAYS fakes here (see the fake_ai fixture and conftest.py).
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.models.call_summary import CallSummary
from app.services import calls as calls_service
from app.services.ai import pipeline, summarize, transcribe

AUDIO = ("call.webm", b"fake-webm-audio-bytes", "audio/webm;codecs=opus")


@pytest.fixture
def fake_ai(monkeypatch):
    """Fake Whisper + Ollama. Change .transcript / .whisper_error / .ollama_error in a test.
    .seen_files records what the fake Whisper got (path + bytes in the file)."""
    fake = SimpleNamespace(
        transcript="Alice: hi Bob. Bob: hi, let's meet on Friday.",
        whisper_error=None,
        ollama_error=None,
        seen_files=[],
        summarized=[],
    )

    def fake_transcribe(audio_path):
        fake.seen_files.append((Path(audio_path), Path(audio_path).read_bytes()))
        if fake.whisper_error:
            raise fake.whisper_error
        return fake.transcript

    def fake_summarize(transcript):
        fake.summarized.append(transcript)
        if fake.ollama_error:
            raise fake.ollama_error
        return "Alice and Bob said hello.\nThey will meet on Friday."

    monkeypatch.setattr(transcribe, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(summarize, "summarize_transcript", fake_summarize)
    return fake


@pytest.fixture
def call_between(db_session):
    """Factory: save a finished call between two users and return its id."""

    def _make(caller, callee, status="completed"):
        start = datetime(2026, 1, 1, 12, 0, 0)
        record = calls_service.save_call(
            db_session,
            caller_id=caller.id,
            callee_id=callee.id,
            call_type="video",
            status=status,
            started_at=start,
            answered_at=start if status == "completed" else None,
            ended_at=start + timedelta(minutes=2),
        )
        return record.id

    return _make


def upload(user, call_id, file=AUDIO):
    return user.client.post(f"/calls/{call_id}/audio", files={"audio": file})


def summary_row(db_session, call_id):
    db_session.expire_all()  # see changes made by the background task
    return db_session.query(CallSummary).filter_by(call_id=call_id).one_or_none()


def history_entry(user, call_id):
    return next(c for c in user.client.get("/calls").json() if c["id"] == call_id)


# ---------- Upload ----------


def test_caller_uploads_and_summary_is_saved(make_user, call_between, db_session, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    response = upload(alice, call_id)

    assert response.status_code == 202
    assert response.json() == {"call_id": call_id, "summary_status": "processing"}
    # The background task already ran (TestClient waits for it)
    row = summary_row(db_session, call_id)
    assert row.status == "done"
    assert row.transcript == fake_ai.transcript
    assert row.summary == "Alice and Bob said hello.\nThey will meet on Friday."
    assert fake_ai.summarized == [fake_ai.transcript]
    # Whisper got exactly the uploaded bytes
    [(path, content)] = fake_ai.seen_files
    assert content == AUDIO[1]
    # ...and the recording was deleted afterwards (privacy)
    assert not path.exists()


def test_both_people_see_the_summary(make_user, call_between, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)
    upload(alice, call_id)

    for user in (alice, bob):
        entry = history_entry(user, call_id)
        assert entry["summary_status"] == "done"
        assert entry["summary"].startswith("Alice and Bob said hello.")


def test_callee_can_upload(make_user, call_between, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    assert upload(bob, call_id).status_code == 202


def test_outsider_cannot_upload(make_user, call_between, db_session, fake_ai):
    alice, bob, carol = make_user("Alice"), make_user("Bob"), make_user("Carol")
    call_id = call_between(alice, bob)

    response = upload(carol, call_id)

    assert response.status_code == 403
    assert response.json() == {"detail": "Only the two people in the call can upload its audio"}
    assert summary_row(db_session, call_id) is None
    assert fake_ai.seen_files == []


def test_unknown_call_404(make_user, fake_ai):
    alice = make_user("Alice")

    assert upload(alice, 9999).status_code == 404


def test_not_logged_in_401(client):
    assert client.post("/calls/1/audio", files={"audio": AUDIO}).status_code == 401


@pytest.mark.parametrize("status", ["rejected", "missed"])
def test_unanswered_call_has_no_audio(make_user, call_between, status, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob, status=status)

    response = upload(alice, call_id)

    assert response.status_code == 400
    assert response.json() == {"detail": "Only answered calls can have a recording"}


def test_second_upload_409(make_user, call_between, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)
    upload(alice, call_id)

    response = upload(bob, call_id)

    assert response.status_code == 409


def test_empty_file_400(make_user, call_between, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    response = upload(alice, call_id, ("call.webm", b"", "audio/webm"))

    assert response.status_code == 400
    assert response.json() == {"detail": "The audio file is empty"}


def test_not_audio_400(make_user, call_between, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    response = upload(alice, call_id, ("notes.txt", b"hello", "text/plain"))

    assert response.status_code == 400
    assert response.json() == {"detail": "The file must be an audio recording"}


def test_video_webm_is_accepted(make_user, call_between, fake_ai):
    # Some browsers label an audio-only WebM recording as video/webm
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    assert upload(alice, call_id, ("call.webm", b"data", "video/webm")).status_code == 202


def test_too_large_413(make_user, call_between, monkeypatch, fake_ai):
    monkeypatch.setattr(calls_service, "MAX_AUDIO_BYTES", 10)
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    response = upload(alice, call_id, ("call.webm", b"x" * 11, "audio/webm"))

    assert response.status_code == 413


# ---------- Status changes ----------


def test_status_is_processing_until_the_pipeline_finishes(make_user, call_between, monkeypatch, fake_ai):
    # Pretend the background work hasn't finished yet
    monkeypatch.setattr(pipeline, "process_call_audio", lambda *args: None)
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    entry = history_entry(alice, call_id)
    assert entry["summary_status"] == "processing"
    assert entry["summary"] is None


def test_call_without_upload_has_no_summary(make_user, call_between):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    entry = history_entry(alice, call_id)
    assert entry["summary_status"] is None
    assert entry["summary"] is None


# ---------- Failures ----------


def test_whisper_failure(make_user, call_between, db_session, fake_ai):
    fake_ai.whisper_error = RuntimeError("Whisper crashed")
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    assert upload(alice, call_id).status_code == 202  # the upload itself worked

    row = summary_row(db_session, call_id)
    assert row.status == "failed"
    assert row.error == "Whisper crashed"
    assert row.transcript is None and row.summary is None
    assert fake_ai.summarized == []  # Ollama was never asked
    assert not fake_ai.seen_files[0][0].exists()  # audio deleted even on failure
    assert history_entry(alice, call_id)["summary_status"] == "failed"


def test_ollama_failure_keeps_transcript(make_user, call_between, db_session, fake_ai):
    fake_ai.ollama_error = ConnectionError("Ollama is not running")
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    row = summary_row(db_session, call_id)
    assert row.status == "failed"
    assert row.transcript == fake_ai.transcript  # Whisper's work is not lost
    assert row.summary is None
    assert "Ollama is not running" in row.error


def test_silence_skips_ollama(make_user, call_between, db_session, fake_ai):
    fake_ai.transcript = ""
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    row = summary_row(db_session, call_id)
    assert row.status == "done"
    assert row.summary == "No speech was detected in this call."
    assert fake_ai.summarized == []


def test_stale_processing_rows_are_marked_failed(make_user, call_between, db_session):
    alice, bob = make_user("Alice"), make_user("Bob")
    stale_id = call_between(alice, bob)
    done_id = call_between(alice, bob)
    db_session.add_all(
        [
            CallSummary(call_id=stale_id, status="processing"),
            CallSummary(call_id=done_id, status="done", summary="ok"),
        ]
    )
    db_session.commit()

    assert pipeline.fail_stale_summaries(db_session) == 1

    assert summary_row(db_session, stale_id).status == "failed"
    assert "restarted" in summary_row(db_session, stale_id).error
    assert summary_row(db_session, done_id).status == "done"


# ---------- KEEP_DEBUG_RECORDINGS (test-only setting) ----------
# conftest points pipeline.DEBUG_RECORDINGS_DIR at a temporary folder.


def debug_copies():
    folder = pipeline.DEBUG_RECORDINGS_DIR
    return sorted(folder.glob("*.webm")) if folder.exists() else []


def test_no_debug_copy_by_default(make_user, call_between, fake_ai):
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    assert debug_copies() == []
    assert not fake_ai.seen_files[0][0].exists()  # recording deleted as normal


@pytest.mark.parametrize("value", ["false", "0", "maybe", ""])
def test_other_values_mean_off(make_user, call_between, fake_ai, monkeypatch, value):
    monkeypatch.setenv("KEEP_DEBUG_RECORDINGS", value)
    alice, bob = make_user("Alice"), make_user("Bob")

    upload(alice, call_between(alice, bob))

    assert debug_copies() == []


def test_debug_copy_is_kept_and_original_deleted(make_user, call_between, fake_ai, monkeypatch):
    monkeypatch.setenv("KEEP_DEBUG_RECORDINGS", "true")
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    copies = debug_copies()
    assert len(copies) == 1
    assert copies[0].name.startswith(f"call-{call_id}-")
    assert copies[0].read_bytes() == AUDIO[1]  # the same bytes as the upload
    assert not fake_ai.seen_files[0][0].exists()  # the original is still deleted


def test_debug_copy_is_kept_when_whisper_fails(make_user, call_between, db_session, fake_ai, monkeypatch):
    monkeypatch.setenv("KEEP_DEBUG_RECORDINGS", "true")
    fake_ai.whisper_error = RuntimeError("Whisper crashed")
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    assert summary_row(db_session, call_id).status == "failed"
    assert len(debug_copies()) == 1


def test_failed_debug_copy_does_not_break_the_summary(make_user, call_between, db_session, fake_ai, monkeypatch):
    monkeypatch.setenv("KEEP_DEBUG_RECORDINGS", "true")

    def broken_copy(*args):
        raise OSError("disk full")

    monkeypatch.setattr(pipeline.shutil, "copyfile", broken_copy)
    alice, bob = make_user("Alice"), make_user("Bob")
    call_id = call_between(alice, bob)

    upload(alice, call_id)

    assert summary_row(db_session, call_id).status == "done"
    assert debug_copies() == []
    assert not fake_ai.seen_files[0][0].exists()  # the original is still deleted
