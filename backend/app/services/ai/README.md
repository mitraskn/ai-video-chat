# AI call summaries: how it works and known limits

After a call ends, the caller's browser uploads the recording. Then, in the background:

1. **Whisper** (`transcribe.py`, faster-whisper, *base* model, on this computer) turns the audio into text.
2. **Ollama** (`summarize.py`, a small local model, e.g. `llama3.2` 3B) turns the text into at most 5 short bullet points.
3. The recording is deleted (`pipeline.py`); the transcript and summary are saved.

Everything runs locally: no audio or text is sent to any internet service.

## Known limits

These come from small, local models. They were seen in the real-speech tests
(`frontend/tests/summary.spec.ts`, run with `npm run test:summary`), which mark them
as expected failures (`test.fail`) with the reasons below.

| Limit | Example from the tests | What would help |
|---|---|---|
| **English only.** Whisper is told the language is English (`language="en"`). Other languages, or calls that mix languages, are not supported: they may be written down badly or as English-sounding words. Even in English, base Whisper can now and then write a misheard word in another script. | "Ooty" → "Oiğó했다" | Remove `language="en"` and let Whisper detect the language (and test this well first). |
| **Rare names may be misheard.** Unusual place or person names are replaced by similar-sounding words. | "Ooty" → "Oate", "OIT", "Oedie" | Hint words for Whisper (`hotwords`) when the names are known in advance. A larger model did not fix this one. |
| **Numbers are sometimes wrong.** Especially numbers spoken as words. Results differ from run to run. | "room 204" → "room 200 and 4" or "room 200" | The *small* Whisper model got "204" right every time in our comparison, but is about 4× slower on a CPU (a 10-minute call ≈ 10 minutes). Switch with `WHISPER_MODEL_PATH=models/whisper-small` in `backend/.env` and restart the backend. |
| **The small summary model can make small mistakes.** It sometimes drops a fact, repeats a fact in other words, keeps a detail from a cut-off last sentence, or adds a comment about the transcript, even though the prompt forbids it. | "lecture notes by tonight" left out; the same exam written twice | A larger Ollama model (more memory, slower). The prompt rules and `clean_summary()` already catch the most common problems. |

## Solved: "almost the whole call missing" in the trip test

Whisper sometimes returned only a fragment ("to already the Saturday.") instead of the
whole call. **Cause:** the test's fake microphone played the sentence in a loop, so the
transcript was the same sentence 3 times. Whisper treats such word-for-word repetition
as "too repetitive" (gzip compression ratio above 2.4), throws its first answer away and
retries with random guesses. A bad guess could write the first fragment and then skip
straight to the end of the audio. (The recordings and the silence filter were fine.)
**Fix:** each test WAV now says its sentence once, with silence around it, like a real call.
**Known risk:** a real call that repeats sentences word for word could still trigger this
retry, but that is rare.

## Also good to know

- **The end of a call can be cut off mid-sentence**, so the last words may be missing or wrong.
- **Whisper can "finish" a cut-off sentence by itself**: once, the small model wrote words that were not in the audio.
- **Summaries can differ a little between calls**, even for the same words: the transcript is never exactly the same, even though the summary settings are fixed (low temperature, fixed seed).
