# Unit tests for the AI helpers. The real Whisper model and Ollama server are
# replaced by fakes (a fake WhisperModel class and a fake httpx.post).
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.ai import summarize, transcribe

# ---------- Ollama (summarize.py) ----------


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass

    def json(self):
        return {"response": self.text}


@pytest.fixture
def fake_ollama(monkeypatch):
    """Replace httpx.post in summarize.py; remembers the request it got."""
    fake = SimpleNamespace(requests=[], reply="Line 1\nLine 2")

    def fake_post(url, json, timeout):
        fake.requests.append({"url": url, "json": json, "timeout": timeout})
        return FakeResponse(fake.reply)

    monkeypatch.setattr(summarize, "httpx", SimpleNamespace(post=fake_post))
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2")
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    return fake


def test_summarize_sends_transcript_to_local_ollama(fake_ollama):
    result = summarize.summarize_transcript("Alice: hello Bob")

    assert result == "- Line 1\n- Line 2"  # turned into bullet points
    [request] = fake_ollama.requests
    assert request["url"] == "http://localhost:11434/api/generate"
    assert request["json"]["model"] == "llama3.2"  # from OLLAMA_MODEL
    assert request["json"]["stream"] is False
    # The transcript goes in "prompt", the rules in "system"
    assert "Alice: hello Bob" in request["json"]["prompt"]
    assert "Alice: hello Bob" not in request["json"]["system"]


def test_prompt_rules(fake_ollama):
    summarize.summarize_transcript("text")

    system = fake_ollama.requests[0]["json"]["system"]
    assert "Write one bullet point per important fact, up to 5" in system
    assert "often 1 to 3" not in system  # old rule: made long calls lose facts
    assert 'starts with "- "' in system
    assert "Never repeat a fact in other words" in system
    assert "Every bullet must be a fact that was said in the call" in system
    assert "Never write about the transcript,\n  the recording or how people spoke" in system
    assert "If a sentence is repeated in the transcript, treat it as said once" in system
    assert "use the version\n  that is said most often" in system
    assert "If the last sentence is\n  unfinished or disagrees with what was said before, ignore it" in system
    assert "dates, days, times, places, tasks and decisions" in system
    assert "Never write the summary as a dialogue" in system
    assert 'Never use speaker labels such as "Person A:"' in system
    assert "Never invent speakers, names or details" in system


def test_prompt_has_one_short_example(fake_ollama):
    summarize.summarize_transcript("text")

    system = fake_ollama.requests[0]["json"]["system"]
    assert system.count("Example of a good summary") == 1
    # The example's answer is itself a good summary: one "- " bullet, no dialogue
    example_answer = system.split("Summary:")[-1].strip()
    assert example_answer == "- The penguins were fed at noon."
    # The old example (slides by Monday) leaked into real summaries: it must be gone
    assert "slides" not in system.lower()


def test_low_temperature_and_fixed_seed(fake_ollama):
    summarize.summarize_transcript("text")

    options = fake_ollama.requests[0]["json"]["options"]
    assert options["temperature"] <= 0.2  # steady, not creative
    assert isinstance(options["seed"], int)  # same transcript → same summary
    assert options["num_ctx"] == 8192


def test_summary_is_cut_to_five_bullets(fake_ollama):
    fake_ollama.reply = "1\n2\n\n3\n4\n5\n6\n7"

    result = summarize.summarize_transcript("text")

    assert result == "- 1\n- 2\n- 3\n- 4\n- 5"  # empty lines removed, max 5 bullets


@pytest.mark.parametrize(
    "reply",
    [
        "* Meet on Friday\n* Finish the report",
        "• Meet on Friday\n• Finish the report",
        "1. Meet on Friday\n2) Finish the report",
        "– Meet on Friday\n  -   Finish the report  ",
    ],
)
def test_bullets_are_normalised(fake_ollama, reply):
    fake_ollama.reply = reply

    result = summarize.summarize_transcript("text")

    assert result == "- Meet on Friday\n- Finish the report"


def test_repeated_lines_are_removed(fake_ollama):
    fake_ollama.reply = "- Meet on Friday\n- Finish the report\n- meet on friday\n* Meet on Friday"

    result = summarize.summarize_transcript("text")

    assert result == "- Meet on Friday\n- Finish the report"


def test_introduction_line_is_removed(fake_ollama):
    fake_ollama.reply = "Here is a summary of the call:\n- Meet on Friday at 3 pm"

    result = summarize.summarize_transcript("text")

    assert result == "- Meet on Friday at 3 pm"


def test_bullet_ending_with_colon_is_kept(fake_ollama):
    # Only a first line that is NOT a bullet counts as an introduction
    fake_ollama.reply = "- Tasks for Friday:\n- Finish the report"

    result = summarize.summarize_transcript("text")

    assert result == "- Tasks for Friday:\n- Finish the report"


def test_times_are_not_mistaken_for_numbered_lines(fake_ollama):
    fake_ollama.reply = "3 pm on Friday: meeting\n- 10 people will join"

    result = summarize.summarize_transcript("text")

    assert result == "- 3 pm on Friday: meeting\n- 10 people will join"


def test_empty_summary_is_an_error(fake_ollama):
    fake_ollama.reply = "  \n "

    with pytest.raises(RuntimeError, match="empty summary"):
        summarize.summarize_transcript("text")


def test_non_local_ollama_url_is_refused(fake_ollama, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "https://ai.example.com")

    with pytest.raises(RuntimeError, match="local AI only"):
        summarize.summarize_transcript("secret call text")
    assert fake_ollama.requests == []  # nothing was sent anywhere


def test_local_ollama_url_from_env(fake_ollama, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:11434/")

    summarize.summarize_transcript("text")

    assert fake_ollama.requests[0]["url"] == "http://127.0.0.1:11434/api/generate"


def test_missing_ollama_model_setting(fake_ollama, monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL")

    with pytest.raises(RuntimeError, match="OLLAMA_MODEL is not set"):
        summarize.summarize_transcript("text")


# ---------- Whisper (transcribe.py) ----------


class FakeWhisperModel:
    """Pretends to be faster_whisper.WhisperModel."""

    created = []

    def __init__(self, path, **kwargs):
        self.path, self.kwargs = path, kwargs
        self.transcribe_calls = []  # the options of every transcribe() call
        FakeWhisperModel.created.append(self)

    def transcribe(self, audio_path, **kwargs):
        self.transcribe_calls.append(kwargs)
        segments = [SimpleNamespace(text=" Hello Bob. "), SimpleNamespace(text=" See you Friday. ")]
        return iter(segments), SimpleNamespace(language="en")


@pytest.fixture
def model_folder(tmp_path, monkeypatch):
    """A folder that looks like a Whisper model, plus the fake model class."""
    folder = tmp_path / "whisper-base"
    folder.mkdir()
    (folder / "model.bin").write_bytes(b"fake")
    monkeypatch.setenv("WHISPER_MODEL_PATH", str(folder))
    FakeWhisperModel.created = []
    monkeypatch.setattr("faster_whisper.WhisperModel", FakeWhisperModel)
    return folder


def test_transcribe_joins_segments(model_folder):
    text = transcribe.transcribe_audio(Path("call.webm"))

    assert text == "Hello Bob. See you Friday."


def test_language_is_english(model_folder):
    transcribe.transcribe_audio(Path("call.webm"))

    [options] = FakeWhisperModel.created[0].transcribe_calls
    assert options["language"] == "en"  # English-only app: no language detection
    assert "multilingual" not in options  # no per-part language detection either
    assert options.get("task", "transcribe") == "transcribe"  # written down, never translated
    assert options["vad_filter"] is True  # silent parts skipped


def test_model_loaded_once_from_local_folder_only(model_folder):
    transcribe.transcribe_audio(Path("a.webm"))
    transcribe.transcribe_audio(Path("b.webm"))

    [model] = FakeWhisperModel.created  # loaded only once
    assert model.path == str(model_folder)
    assert model.kwargs["local_files_only"] is True  # never downloads


def test_missing_model_path_setting(model_folder, monkeypatch):
    monkeypatch.delenv("WHISPER_MODEL_PATH")

    with pytest.raises(RuntimeError, match="WHISPER_MODEL_PATH is not set"):
        transcribe.transcribe_audio(Path("call.webm"))


def test_folder_without_model(model_folder):
    (model_folder / "model.bin").unlink()

    with pytest.raises(RuntimeError, match="No Whisper model found"):
        transcribe.transcribe_audio(Path("call.webm"))
    assert FakeWhisperModel.created == []


def test_relative_model_path_is_inside_backend(monkeypatch):
    monkeypatch.setenv("WHISPER_MODEL_PATH", "models/does-not-exist")

    with pytest.raises(RuntimeError) as error:
        transcribe.transcribe_audio(Path("call.webm"))
    assert str(transcribe.BACKEND_DIR / "models" / "does-not-exist") in str(error.value)
