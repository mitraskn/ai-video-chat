---
paths:
  - "backend/app/services/ai/**"
---
# AI Rules
- Create the summary only after the call has ended.
- Keep the summary short (5 lines or less).
- Use only local tools (Whisper and Ollama); never send audio or text to any internet service.
- Tell both users that the call is being recorded for the summary.
