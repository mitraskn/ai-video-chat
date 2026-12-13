# The AI pipeline for one call: audio file → Whisper transcript → Ollama summary.
# Runs in the background after the audio upload (the call has already ended).
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from app.models.call_summary import DONE, FAILED, PROCESSING, CallSummary
from app.services.ai import summarize, transcribe

logger = logging.getLogger(__name__)

NO_SPEECH_SUMMARY = "No speech was detected in this call."

# TEST-ONLY: with KEEP_DEBUG_RECORDINGS=true in backend/.env, a copy of each
# recording is kept here (to investigate transcription problems). Off by default:
# normally recordings are deleted after transcription. Never turn it on in production.
DEBUG_RECORDINGS_DIR = Path(__file__).resolve().parents[3] / "debug-recordings"


def keep_debug_recordings() -> bool:
    return os.getenv("KEEP_DEBUG_RECORDINGS", "").strip().lower() in {"1", "true", "yes"}


def _save_debug_copy(audio_path: Path) -> None:
    """Copy the recording to DEBUG_RECORDINGS_DIR. A failed copy is only logged."""
    try:
        DEBUG_RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = DEBUG_RECORDINGS_DIR / f"{Path(audio_path).stem}-{stamp}{Path(audio_path).suffix}"
        shutil.copyfile(audio_path, target)
        logger.warning("KEEP_DEBUG_RECORDINGS is on: kept a copy at %s", target)
    except OSError:
        logger.exception("Could not keep a debug copy of %s", audio_path)


def process_call_audio(summary_id: int, audio_path: Path, session_factory: Callable[[], Session]) -> None:
    """Transcribe + summarize, then save the result. Never raises: errors are saved as "failed"."""
    transcript = None
    if keep_debug_recordings():
        _save_debug_copy(audio_path)  # BEFORE Whisper, so it is kept even if Whisper crashes
    try:
        transcript = transcribe.transcribe_audio(audio_path)
        if transcript:
            summary = summarize.summarize_transcript(transcript)
        else:
            summary = NO_SPEECH_SUMMARY  # nothing to summarize: don't ask Ollama
        _save(session_factory, summary_id, DONE, transcript=transcript, summary=summary)
    except Exception as error:
        logger.exception("AI summary failed for call summary %s", summary_id)
        # Keep the transcript if Whisper worked and only Ollama failed
        _save(session_factory, summary_id, FAILED, transcript=transcript, error=str(error)[:500])
    finally:
        # Privacy: the recording is only needed for transcription, so delete it
        Path(audio_path).unlink(missing_ok=True)


def _save(session_factory, summary_id: int, status: str, transcript=None, summary=None, error=None) -> None:
    with session_factory() as db:
        row = db.get(CallSummary, summary_id)
        if row is None:
            return
        row.status = status
        row.transcript = transcript
        row.summary = summary
        row.error = error
        db.commit()


def fail_stale_summaries(db: Session) -> int:
    """At server start: summaries still "processing" were interrupted by a restart.
    Mark them failed (their audio may be gone). Returns how many were changed."""
    stale = db.query(CallSummary).filter(CallSummary.status == PROCESSING).all()
    for row in stale:
        row.status = FAILED
        row.error = "The server restarted before the summary was finished"
    db.commit()
    return len(stale)
