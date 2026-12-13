# Speech to text with faster-whisper, using the model files in WHISPER_MODEL_PATH.
# Runs fully on this computer; the model is never downloaded from the internet.
import os
import threading
from pathlib import Path

import app.database  # noqa: F401  (loads backend/.env)

BACKEND_DIR = Path(__file__).resolve().parents[3]  # .../backend

_model = None  # loaded once, then reused (loading takes a few seconds)
_model_lock = threading.Lock()  # two uploads at once must not load it twice


def _model_folder() -> Path:
    value = os.getenv("WHISPER_MODEL_PATH")
    if not value:
        raise RuntimeError("WHISPER_MODEL_PATH is not set in backend/.env")
    folder = Path(value)
    if not folder.is_absolute():
        folder = BACKEND_DIR / folder  # e.g. "models/whisper-base" → backend/models/whisper-base
    if not (folder / "model.bin").exists():
        raise RuntimeError(f"No Whisper model found in {folder}")
    return folder


def _load_model():
    global _model
    with _model_lock:
        if _model is None:
            # Imported here (not at the top) because it is slow to import,
            # and the rest of the app doesn't need it.
            from faster_whisper import WhisperModel

            _model = WhisperModel(
                str(_model_folder()),
                device="cpu",
                compute_type="int8",  # smaller numbers = faster on a normal CPU
                local_files_only=True,  # never try to download anything
            )
    return _model


TRANSCRIBE_OPTIONS = {
    # Skip silent parts (Whisper sometimes "hears" words in silence)
    "vad_filter": True,
    # The app is English-only: telling Whisper the language skips its own
    # language detection, which can guess wrong on short or unclear audio.
    # (See README.md in this folder for the known limits.)
    "language": "en",
}


def transcribe_audio(audio_path: Path) -> str:
    """Return the spoken text in the audio file ("" if nobody spoke)."""
    model = _load_model()
    segments, _info = model.transcribe(str(audio_path), **TRANSCRIBE_OPTIONS)
    # segments is a generator: the real work happens while we loop over it
    return " ".join(segment.text.strip() for segment in segments).strip()
