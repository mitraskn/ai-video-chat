# Tests for scripts/try_summary.py. Whisper and Ollama are replaced by fakes,
# so these tests are fast and need neither of them running.
import httpx
import pytest

from app.services.ai import summarize, transcribe
from app.services.ai.pipeline import NO_SPEECH_SUMMARY
from scripts import try_summary


@pytest.fixture
def audio_file(tmp_path):
    path = tmp_path / "my-voice.ogg"
    path.write_bytes(b"fake audio")  # the fakes below never read it
    return path


@pytest.fixture
def fake_ai(monkeypatch):
    """Fake Whisper and Ollama; remembers what was sent to Ollama."""
    calls = {"ollama": []}

    def fake_transcribe(path):
        return "Let's meet on Friday at 3 pm."

    def fake_summarize(text):
        calls["ollama"].append(text)
        return "- Meeting on Friday at 3 pm."

    monkeypatch.setattr(transcribe, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(summarize, "summarize_transcript", fake_summarize)
    return calls


def test_prints_transcript_and_summary(audio_file, fake_ai, capsys):
    exit_code = try_summary.main([str(audio_file)])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Let's meet on Friday at 3 pm." in output  # transcript
    assert "- Meeting on Friday at 3 pm." in output  # summary
    assert fake_ai["ollama"] == ["Let's meet on Friday at 3 pm."]  # the transcript went to Ollama


def test_audio_file_is_never_deleted(audio_file, fake_ai):
    try_summary.main([str(audio_file)])

    assert audio_file.exists()  # unlike the app's pipeline, which deletes uploads


def test_no_speech_skips_ollama(audio_file, fake_ai, monkeypatch, capsys):
    monkeypatch.setattr(transcribe, "transcribe_audio", lambda path: "")

    exit_code = try_summary.main([str(audio_file)])

    assert exit_code == 0
    assert NO_SPEECH_SUMMARY in capsys.readouterr().out
    assert fake_ai["ollama"] == []  # Ollama not asked


def test_missing_file(tmp_path, fake_ai, capsys):
    exit_code = try_summary.main([str(tmp_path / "nope.ogg")])

    assert exit_code == 1
    assert "file not found" in capsys.readouterr().err


def test_ollama_not_running(audio_file, fake_ai, monkeypatch, capsys):
    def ollama_down(text):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(summarize, "summarize_transcript", ollama_down)

    exit_code = try_summary.main([str(audio_file)])

    assert exit_code == 1
    assert "Ollama is not running" in capsys.readouterr().err


def test_whisper_error_is_shown_clearly(audio_file, fake_ai, monkeypatch, capsys):
    def broken(path):
        raise RuntimeError("WHISPER_MODEL_PATH is not set in backend/.env")

    monkeypatch.setattr(transcribe, "transcribe_audio", broken)

    exit_code = try_summary.main([str(audio_file)])

    assert exit_code == 1
    assert "Error (Whisper): WHISPER_MODEL_PATH is not set" in capsys.readouterr().err


def test_wrong_number_of_arguments(capsys):
    assert try_summary.main([]) == 2
    assert "Usage" in capsys.readouterr().err
