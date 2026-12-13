# Summary with Ollama (a local AI model server) at http://localhost:11434.
import os
import re
from urllib.parse import urlparse

import httpx

from app.services.email import get_setting

DEFAULT_OLLAMA_URL = "http://localhost:11434"
# Only local addresses are allowed: the transcript must never leave this computer
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_LINES = 5

# The rules go in Ollama's "system" field (small models follow them better
# there); the "prompt" field only holds the transcript.
SYSTEM_PROMPT = f"""You summarize transcripts of phone and video calls.

Rules:
- Write one bullet point per important fact, up to {MAX_LINES}.
  Each bullet is on its own line and starts with "- ".
- Each bullet states one fact from the call, in your own words. Never repeat a fact in other words.
- Every bullet must be a fact that was said in the call. Never write about the transcript,
  the recording or how people spoke (for example that something was repeated, or that
  no other details were given).
- If a sentence is repeated in the transcript, treat it as said once.
- If something is said several times with slightly different details, use the version
  that is said most often.
- The recording can stop in the middle of the last sentence. If the last sentence is
  unfinished or disagrees with what was said before, ignore it.
- Keep important details: dates, days, times, places, tasks and decisions.
- Never write the summary as a dialogue. Never use speaker labels such as "Person A:", "Speaker 1:" or "Caller:".
- Never invent speakers, names or details that are not in the transcript.
- No title and no introduction: write only the bullet points.

Example of a good summary (made up on purpose: nothing like a real call, so its
words are easy to spot if the model copies them; tests/summary.spec.ts checks this)
Transcript: Did the zookeeper feed the penguins? Yes, the penguins were fed at noon. Did the zookeeper feed the penguins?
Summary:
- The penguins were fed at noon."""

PROMPT = """Transcript:
{transcript}"""

# Low temperature + fixed seed: the same transcript gives (nearly) the same summary
TEMPERATURE = 0.1
SEED = 42

# A list marker at the start of a line: "-", "*", "•", "–" or "1." / "1)"
BULLET_MARKER = re.compile(r"^(?:[-*•–]|\d+[.)])\s*")


def _ollama_url() -> str:
    url = os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL).rstrip("/")
    if urlparse(url).hostname not in LOCAL_HOSTS:
        raise RuntimeError("OLLAMA_URL must point to this computer (local AI only)")
    return url


def clean_summary(text: str, max_lines: int = MAX_LINES) -> str:
    """Tidy the model's answer into at most max_lines "- " bullet points.

    Small models don't always obey the prompt, so this:
      - turns every line into a "- " bullet ("* x", "• x", "1. x" → "- x"),
      - drops an introduction line like "Here is the summary:",
      - drops exact repeats (ignoring capitals),
      - keeps at most max_lines bullets.
    """
    bullets: list[str] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        has_marker = BULLET_MARKER.match(line) is not None
        content = BULLET_MARKER.sub("", line, count=1).strip()
        if not content:
            continue
        # An introduction: the first line, not a bullet, ending with ":"
        if not bullets and not has_marker and content.endswith(":"):
            continue
        if content.lower() in seen:
            continue
        seen.add(content.lower())
        bullets.append(f"- {content}")
    return "\n".join(bullets[:max_lines])


def summarize_transcript(transcript: str) -> str:
    """Ask Ollama for a short bullet-point summary (5 bullets or less) of the transcript."""
    response = httpx.post(
        f"{_ollama_url()}/api/generate",
        json={
            "model": get_setting("OLLAMA_MODEL"),
            "system": SYSTEM_PROMPT,
            "prompt": PROMPT.format(transcript=transcript),
            "stream": False,  # one complete answer instead of word-by-word pieces
            "options": {
                "num_ctx": 8192,  # room for longer transcripts
                "temperature": TEMPERATURE,
                "seed": SEED,
            },
        },
        timeout=300,  # a small local model on a CPU can take a while
    )
    response.raise_for_status()  # turn HTTP errors (e.g. unknown model) into exceptions
    summary = clean_summary(response.json().get("response", ""))
    if not summary:
        raise RuntimeError("Ollama returned an empty summary")
    return summary
