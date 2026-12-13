---
paths:
  - "frontend/lib/webrtc.ts"
  - "frontend/lib/socket.ts"
  - "frontend/app/call/**"
  - "backend/app/routers/ws.py"
---
# Call Rules
- Only friends can call each other; check this on the backend.
- When a call ends, always stop the camera and microphone.
- If the friend rejects the call, show the caller "<name> declined the call".
- If the friend is offline, show the caller "<name> is offline" (never ring forever).
