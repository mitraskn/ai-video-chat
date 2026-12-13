# Try the AI call summary on your own audio file, with the app's real settings.
#
# Run from inside backend/:
#   uv run python -m scripts.try_summary samples/my-recording.m4a
#
# Same code as the app: Whisper (model from WHISPER_MODEL_PATH in backend/.env,
# English only) and Ollama (OLLAMA_MODEL, same prompt and settings).
# Needs Ollama running; the backend server does NOT need to run.
# Your audio file is NEVER deleted and nothing is saved: the transcript and
# summary are only printed here. (Keep recordings in backend/samples/, which
# .gitignore keeps out of git.)
import sys
import time
from pathlib import Path

import httpx

import app.database  # noqa: F401  (loads backend/.env, like the app does)
from app.services.ai import summarize, transcribe
from app.services.ai.pipeline import NO_SPEECH_SUMMARY

USAGE = "Usage (inside backend/):  uv run python -m scripts.try_summary <audio file>"


def try_summary(audio_path: Path) -> int:
    """Print the transcript and summary of one audio file. Returns the exit code (0 = OK)."""
    if not audio_path.is_file():
        print(f"Error: file not found: {audio_path}", file=sys.stderr)
        return 1
    print(f"File: {audio_path}")

    # --- 1. Whisper: audio → text (the app's own function, same settings) ---
    started = time.perf_counter()
    try:
        transcript = transcribe.transcribe_audio(audio_path)
    except Exception as error:  # missing model/setting, or a file Whisper can't read
        print(f"Error (Whisper): {error}", file=sys.stderr)
        return 1
    whisper_seconds = time.perf_counter() - started
    print(f"\n--- Transcript (Whisper, {whisper_seconds:.1f} s) ---")
    print(transcript or "(nothing)")

    # --- 2. Ollama: text → summary (skipped when nobody spoke, like the app) ---
    if not transcript:
        summary, ollama_note = NO_SPEECH_SUMMARY, "Ollama not needed"
    else:
        started = time.perf_counter()
        try:
            summary = summarize.summarize_transcript(transcript)
        except httpx.ConnectError:
            print("Error: Ollama is not running. Start Ollama, then try again.", file=sys.stderr)
            return 1
        except (httpx.HTTPError, RuntimeError) as error:  # e.g. unknown model, empty answer
            print(f"Error (Ollama): {error}", file=sys.stderr)
            return 1
        ollama_note = f"Ollama, {time.perf_counter() - started:.1f} s"

    print(f"\n--- Summary ({ollama_note}) ---")
    print(summary)
    return 0


def main(args: list[str] | None = None) -> int:
    args = sys.argv[1:] if args is None else args
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    return try_summary(Path(args[0]))


if __name__ == "__main__":
    sys.exit(main())
