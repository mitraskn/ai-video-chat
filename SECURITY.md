# Security

How this app protects accounts and data, what must change before it goes live,
and the known limits. Based on a security review of the whole project
(Phase 7). Numbers (#1, #2…) refer to that review.
The full requirements are in the [SRS](docs/SRS.md).

## Already in place

- **Passwords** are stored only as bcrypt hashes. New passwords need at least 10
  characters, must not be a very common password (`backend/app/services/common_passwords.txt`)
  and must not contain your email name (#18).
- **Logins end for real**: logout, password change and password reset raise `users.token_version`,
  so every older login token stops working, on all devices, including copied tokens
  and open call connections (#1). Call connections also close when the login expires.
- **Too many attempts are blocked** with `429`, in memory
  (`backend/app/services/rate_limit.py`) (#2):

  | What | Limit |
  |---|---|
  | Wrong passwords, per account | 5 in 15 min, then the account is locked for 15 min |
  | Wrong passwords, per IP | 30 in 15 min |
  | Wrong current password on "change password" | 5 in 15 min, per user |
  | Resend verification | 1 per email every 2 min, 10 per IP in 15 min |
  | Sign-ups, per IP | 20 in 10 min |
  | Forgot password emails | 1 per email every 2 min, 10 per IP in 15 min |
  | Reset password attempts, per IP | 20 in 15 min |

- **Password reset links** are signed tokens just for resetting (they can't be used to
  log in), expire after 30 minutes and work only once. "Forgot password" gives the same
  reply for every email, so it doesn't show which emails have accounts.

- **Emails stay private**: search, friend requests and "Find people" show names only.
  Someone can only be found by email with their full, exact address.
  Friends see each other's email (#3).
- **Uploads are checked before they are read**: no valid login → `401`, too large → `413`,
  before any byte is read. Files are saved to disk in pieces, never fully in memory (#4).
- **`JWT_SECRET` must be strong**: the backend refuses to start if it is shorter than
  32 characters (#13). Make one with:
  `uv run python -c "import secrets; print(secrets.token_urlsafe(48))"`
- **Secrets never go into git**: `.env` files are ignored in the root, `backend/` and
  `frontend/` `.gitignore` files, plus `backend/samples/` (your recordings),
  `backend/uploads/`, `backend/models/` and `.claude/settings.local.json` (#17).

## Before deployment

These are fine on `localhost`, but must be done before the app is put online:

- [ ] **Secure cookie (#5)**: set `secure=True` for the login cookie
  (`set_login_cookie` in `backend/app/services/auth.py`), so it is only sent over HTTPS.
  Otherwise anyone on the same network can read it and log in as the user.
- [ ] **Sign-up email ownership (#6)**: anyone can sign up with someone else's
  email, which blocks the real owner. "Email already registered" also tells
  anyone which emails have accounts. Reply the same way whether the email
  exists or not, and send the owner an email instead. (The password-reset flow is
  done: see "Password reset links" above.)
- [ ] **CORS from settings (#15)**: build `allow_origins` in `backend/app/main.py` from
  the `FRONTEND_URL` setting instead of the hard-coded `http://localhost:3000`. Never use `*`.
- [ ] **API docs off (#16)**: turn off `/docs`, `/redoc` and `/openapi.json`
  (`FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`). They give attackers a map of the API.
- [ ] **`RATE_LIMIT_SKIP_LOCALHOST` must be `false` or removed** from `backend/.env`.
  It exists only so the end-to-end tests can sign up many users from this computer.
- [ ] **`KEEP_DEBUG_RECORDINGS` must be `false` or removed** from `backend/.env`, and
  `backend/debug-recordings/` emptied. When on, it keeps a copy of every call recording
  (people's voices) instead of deleting it after transcription. It is only for testing.
- [ ] **Real client IP behind a proxy**: the per-IP limits use the address that connects
  to the backend. Behind a reverse proxy, that is the proxy for everyone. Configure
  uvicorn's `--proxy-headers` / `--forwarded-allow-ips` for your proxy only.
- [ ] **One server process**: the limits and the call hub are kept in memory. With several
  backend processes, each has its own copy. Move them to shared storage (e.g. Redis) first.

## Known limits

Accepted for now. Each could be improved later:

- **#7 Verification emails**: resending is limited (see above), but every email
  creates another valid 24-hour link. Old links are not cancelled when a new one is sent.
- **#8 Fake "missed calls"**: a friend can call and hang up again and again. Each
  time, a missed-call row is saved and you see an incoming-call popup. Only friends
  can do this, and you can remove them. A per-user limit on call requests would stop it.
- **#9 WebSocket messages**: there is no limit on how many messages per second a user
  can send. The WebRTC setup data (offer, answer, ICE) is passed to the friend without
  checking its shape. A friend in a call could send huge or strange data and freeze the
  other person's tab. `media_state` is checked. A message size and rate limit would help.
- **#10 Who uploads the recording**: the app only records and uploads on the caller's
  side, but the backend accepts an upload from either person in the call, and the
  first upload counts. The file type is only checked by the label the browser sends,
  so a participant could upload made-up audio (for example with a script), and the
  summary of it is shown to both. Checking the file's real type and letting only the
  caller upload on the backend too would help.
- **#11 Leftover data**: if the server stops while a recording is waiting for
  transcription, the audio file can stay in `backend/uploads/`. Full transcripts are
  kept in the database with no expiry (they are not shown in the app).
- **#12 Same-site requests (CSRF)**: the login cookie uses `SameSite=Lax`. A page from
  another port on `localhost` (or a sibling subdomain in production) counts as the
  same site, and could, for example, make your browser accept a friend request.
  A custom request header or CSRF token on such requests would stop it.
- **#14 Scripts with a stolen cookie**: the call connection accepts clients without an
  `Origin` header (e.g. scripts), because the login cookie is still required. Since #1,
  a stolen cookie stops working on logout or password change, and at the latest when it
  expires (1 day).
