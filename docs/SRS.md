# Software Requirements Specification (SRS)

**Product:** AI Video & Audio Chat
**Standard:** structure based on IEEE 830-1998
**Date:** 5 December 2026

---

## 1. Introduction

### 1.1 Purpose

This document describes what the AI Video & Audio Chat app does and how well it must do it.
It is written for the developer, reviewers and teachers, and for anyone who works on the app later.
Every requirement below matches the current code.

### 1.2 Scope

AI Video & Audio Chat is a web app. Users sign up, verify their email, add friends,
make one-to-one video or audio calls, and get a short AI summary of each call.

**In scope:**

- Sign up, email verification, log in and log out.
- Forgot password: a reset link by email.
- Searching for people, friend requests and a friends list.
- One-to-one video and audio calls between friends, in the browser.
- Recording the call audio and making an AI summary on the same computer.
- Call history with the AI summary.
- A profile page and password change.
- Light and dark themes.

**Out of scope (the app does not do these):**

- Group calls (more than two people).
- Text chat or messages.
- Removing a friend or blocking a user.
- Changing the email address.
- Mobile apps (it runs in a web browser only).
- Calls in languages other than English.
- AI services on the internet (all AI runs locally).
- Showing the full transcript to users (only the summary is shown).

### 1.3 Word meanings

| Word | Meaning |
|---|---|
| User | A person with an account. |
| Verified user | A user who opened the link in the verification email. |
| Friend | Another user with an accepted friend request between you (it doesn't matter who sent it). |
| Caller / callee | The person who starts a call / the person who is called. |
| WebRTC | A browser feature that sends video and audio directly between two browsers. |
| Signaling | Messages that set up a WebRTC call (offer, answer, ICE candidates). They go through the server. |
| ICE candidate | A possible network address for the WebRTC connection. |
| STUN server | An internet server that tells a browser its public network address. |
| WebSocket | A connection that stays open, so the server can send messages to the browser at any time. |
| JWT | JSON Web Token. A signed token. The app uses one as the login token. |
| bcrypt | A slow hashing method for passwords. Only the hash is stored, never the password. |
| `token_version` | A number stored for each user. Raising it ends all older logins (and unused password reset links). |
| Reset link | The link in the "Reset your password" email. It lets the user choose a new password. |
| Rate limit | A maximum number of attempts in a time window. Going over it gives HTTP `429`. |
| Whisper | A speech-to-text model (faster-whisper). It turns call audio into a transcript. |
| Ollama | A program that runs AI language models on this computer. It writes the summary. |
| Transcript | The text of what was said in a call. |
| Mailpit | A test email server and inbox. It catches emails during development. |
| SMTP | The standard way to send email. |
| record_id | The id of a saved call in the `calls` table. |

### 1.4 References

- [mermaid/diagrams.md](../mermaid/diagrams.md): workflow diagrams drawn from the code.
- [user-guide/USER-GUIDE.md](../user-guide/USER-GUIDE.md): how to use the app, for normal users.
- [SECURITY.md](../SECURITY.md): security measures, deployment checklist and known limits.
- [backend/app/services/ai/README.md](../backend/app/services/ai/README.md): how the AI summary works and its limits.
- [CLAUDE.md](../CLAUDE.md): tech stack and how to run the app.
- IEEE Std 830-1998, *Recommended Practice for Software Requirements Specifications*.

---

## 2. Overall description

### 2.1 Product perspective

The app has three parts (see [Figure 1](#a1-architecture)):

- **Frontend:** a Next.js app in the browser.
- **Backend:** a FastAPI server with a REST API and one WebSocket (`/ws`).
- **Database:** MySQL, used through SQLAlchemy.

The video and audio of a call go **directly between the two browsers** (WebRTC).
The server only passes the setup messages.
After a call, the backend uses Whisper and Ollama on the same computer to make the summary.

### 2.2 Users

| User type | What they can do |
|---|---|
| Visitor (not logged in) | See the home page, sign up, verify their email, log in, ask for a new verification email, and reset a forgotten password. |
| Verified user (logged in) | Everything else: friends, calls, call history, profile, password change, log out. |

There is no admin role. Every user has the same rights.
Anyone can switch the theme, logged in or not.

### 2.3 Main features

1. **Accounts:** sign up, log in, log out, and reset a forgotten password.
2. **Email verification:** a link by email. Only verified users can log in.
3. **Friends:** search, send, accept and reject requests, and a friends list.
4. **Calls:** one-to-one video or audio calls between friends.
5. **AI summary:** the call audio is turned into a short bullet-point summary.
6. **Call history:** past calls with their status and summary.
7. **Profile:** name, bio, city, friend count, video and audio call counts, and password change.
8. **Themes:** light and dark.

### 2.4 Tools and technologies

| Part | Tools |
|---|---|
| Frontend | Next.js (React, TypeScript), Tailwind CSS, WebRTC, Web Audio API, MediaRecorder |
| Backend | Python, FastAPI, Uvicorn, Pydantic, PyJWT, bcrypt, smtplib |
| Database | MySQL with SQLAlchemy |
| AI | faster-whisper (*base* model, on the CPU), Ollama (a small local model, for example `llama3.2` 3B) |
| Email | SMTP (Mailpit in development) |
| Testing | pytest + pytest-cov (backend), Playwright (frontend) |
| Package tools | uv (Python), npm (JavaScript) |

### 2.5 Constraints

- **One server process.** The rate limits and the call hub (who is online, which calls are active) are kept in memory.
  Running several backend processes would give each one its own copy.
- **Local AI only.** Audio and transcripts must never be sent to an internet service.
  The backend refuses an `OLLAMA_URL` that does not point to this computer.
- **English only.** Whisper is told the language is English.
- **Localhost setup.** CORS allows only `http://localhost:3000`. The login cookie is not yet marked `secure`.
  See the "Before deployment" list in [SECURITY.md](../SECURITY.md).
- **Secrets in `.env` only.** `JWT_SECRET`, the database password and the SMTP settings come from `backend/.env`.
  The backend refuses to start if `JWT_SECRET` is shorter than 32 characters.

### 2.6 Assumptions and dependencies

- The user has a modern browser (Chrome, Edge or Firefox) with a camera and microphone, and allows the browser to use them.
- MySQL is running and reachable.
- An SMTP server is running (Mailpit in development).
- Ollama is running on this computer with the chosen model downloaded.
- The Whisper model files are on disk (`WHISPER_MODEL_PATH`). The app never downloads them.
- Both browsers can reach each other with the help of a public STUN server.
  There is no TURN server (see [A.9](#a9-known-limits)).

---

## 3. Functional requirements

### 3.1 Accounts

- **FR-1** A visitor can sign up with a name, an email and a password.
- **FR-2** The name is trimmed and must be 1 to 100 characters long.
- **FR-3** The email must be a valid email address. It is changed to lowercase before it is saved or looked up.
- **FR-4** A new password must:
  - have at least 10 characters,
  - be at most 72 bytes long,
  - not be in the list of common passwords,
  - not contain the part of the email before the `@`.
- **FR-5** Signing up with an email that already has an account gives `400` "Email already registered".
- **FR-6** A new account is saved as **not verified**. The password is saved only as a bcrypt hash.
- **FR-7** A user logs in with their email and password. On success, the backend sets an `httpOnly` login cookie that is valid for 1 day.
- **FR-8** A wrong email and a wrong password give the same reply: `401` "Invalid email or password".
- **FR-9** Logging out deletes the cookie, ends **all** of the user's logins on all devices, and closes their call connection.
- **FR-10** Private pages send a user who is not logged in to the login page.

### 3.2 Email verification

- **FR-11** After sign-up, the backend sends a verification email in the background. The sign-up reply does not wait for the mail server.
- **FR-12** The email contains a link with a signed token. The link is valid for 24 hours.
- **FR-13** Opening a valid link marks the user as verified and redirects to `/login?verified=1`.
  The login page then shows "Email verified, you can log in now".
- **FR-14** An invalid or expired link redirects to `/login?verified=0`. The login page shows "Link invalid or expired" and a "Resend verification email" button.
- **FR-15** A user who is not verified cannot log in. They get `403` "Please verify your email first", and the login page shows the resend button.
- **FR-16** A user can ask for a new verification email. The reply is always the same, whether or not the email has an account.
- **FR-17** If sending an email fails, the error is only logged. Sign-up still works.

### 3.3 Friends

- **FR-18** A user can search for people. The results only show verified users, never the user themselves, and at most 50 results, sorted by name.
- **FR-19** A search without `@` matches part of the **name**, ignoring capitals.
  A search with `@` only finds a user whose email matches **exactly**.
- **FR-20** Search results and friend requests show names only, never emails.
- **FR-21** Each search result shows the relationship: "Add friend" button, "Request sent", "Sent you a request" or "Added as friends".
- **FR-22** A user can send a friend request to another verified user. The request starts as **pending**.
- **FR-23** A friend request is refused when it goes to yourself, when you are already friends, or when a pending request already exists between the two users (in either direction).
- **FR-24** Only the receiver can accept or reject a request. A request that was already answered cannot be answered again.
- **FR-25** A rejected request does not block a new one. Sending again creates a new pending request.
- **FR-26** The Friends page shows four lists: my friends, requests received, requests sent, and find people.
- **FR-27** The friends list shows each friend's name and email, sorted by name. Friends can see each other's email.

### 3.4 Calls

- **FR-28** A user can start a **video** call or an **audio** call with a friend from the Friends page.
- **FR-29** The backend checks that the two users are friends. If they aren't, the caller gets "You can only call friends".
- **FR-30** If the friend is offline, the caller gets "<name> is offline" at once, and the call is saved as **missed**.
- **FR-31** If the caller or the friend is already in a call, the caller gets "You are already in a call" or "<name> is in another call".
- **FR-32** The friend sees an incoming-call popup on any page, with the caller's name, the call type, Accept and Reject buttons, and the recording notice.
- **FR-33** If the friend rejects the call, the caller sees "<name> declined the call", and the call is saved as **rejected**.
- **FR-34** If nobody answers within 20 seconds, the caller sees "No answer", the popup closes, and the call is saved as **missed**.
- **FR-35** If the caller hangs up before the call is answered, the call is saved as **missed**.
- **FR-36** After the call is accepted, the browsers set up WebRTC through the server (offer, answer, ICE candidates). The server only passes these messages on, and only after the call is accepted.
- **FR-37** The call page shows:
  - the friend's video large and your own video small (video call), or both avatars (audio call),
  - the friend's name and a call timer,
  - "This call is recorded for an AI summary",
  - buttons for mute, camera on/off (video calls only) and end call.
- **FR-38** When a user mutes or turns off their camera, the friend is told. The friend sees a "muted" icon, or an avatar instead of the video.
- **FR-39** When a call ends in any way, the camera and microphone are stopped.
- **FR-40** When a user goes offline during a call (tab closed, logged out, lost connection), the call ends. An answered call is saved as **completed**, and a ringing one as **missed**.
- **FR-41** When a call ends, one row is saved in the `calls` table with the type, status, start and end time, and talk time in seconds. Talk time only counts from when the call was answered.
- **FR-42** A user can have only one call connection at a time. Opening the app in a new tab closes the older tab's connection.
- **FR-43** The call connection closes when the login expires, on logout, on a password change, and on a password reset.

### 3.5 AI summary

- **FR-44** Both people are told on screen that the call is recorded for an AI summary (on the incoming-call popup and on the call page).
- **FR-45** In the app, only the **caller's** browser records the call. It mixes both people's audio (not the video) into one file.
- **FR-46** After the call ends, the caller's browser uploads the recording to `POST /calls/{record_id}/audio`.
  The page shows "Uploading recording…", then "Recording uploaded…" or "The recording could not be uploaded".
- **FR-47** The backend accepts an upload only when:
  - the user is logged in (`401` otherwise),
  - the file is at most 100 MB (`413` otherwise),
  - the user is one of the two people in the call (`403` otherwise),
  - the call was answered (status **completed**), and the file is a non-empty audio recording (`400` otherwise),
  - no audio was uploaded for this call before (`409` otherwise).

  The backend accepts the upload from **either** person in the call, and the first upload counts.
  (The app itself only uploads from the caller's side.)
- **FR-48** A good upload gets `202 Accepted`. A summary row is saved with status **processing**.
- **FR-49** In the background, Whisper turns the audio into a transcript. Silent parts are skipped.
- **FR-50** If there is no speech, the summary is "No speech was detected in this call." Ollama is not called.
- **FR-51** Otherwise, Ollama writes the summary: at most **5 bullet points**, each one a fact from the call.
  The backend tidies the answer (bullet format, no intro line, no exact repeats, at most 5 lines).
- **FR-52** When it works, the status becomes **done**. When something fails, the status becomes **failed** and the error is saved.
- **FR-53** The audio file is deleted after processing, whether it worked or not.
- **FR-54** When the backend starts, summaries still marked **processing** (stopped by a restart) are marked **failed**.

### 3.6 Call history

- **FR-55** The Call history page shows the user's newest 50 calls, both made and received, newest first.
- **FR-56** Each call shows:
  - the friend's name,
  - video or audio, and incoming or outgoing,
  - a status badge: Completed, Declined or Missed,
  - the talk time (completed calls only),
  - the date and time in the user's own time zone.
- **FR-57** Each call shows its summary state:
  - "Summary in progress…" (processing),
  - "AI summary" with the bullet points (done),
  - "Summary could not be created" (failed),
  - nothing when there is no recording.
- **FR-58** While any summary is processing, the page checks again every 5 seconds, so the summary appears without a reload.
- **FR-59** The home page (logged in) shows the last 3 calls in short form, with a "See all" link to Call history.

### 3.7 Profile

- **FR-60** A logged-in user can see their profile: name, email, bio, city, the date they joined, number of friends, number of **video calls** and number of **audio calls**.
  Both call counts include every saved call (completed, declined or missed), made or received.
- **FR-61** A user can change their name (1–100 characters), bio (up to 160 characters) and city (up to 60 characters).
  An empty bio or city is saved as empty. The email cannot be changed.
- **FR-62** A user can only see and change their own profile. There is no user id in the URL.
- **FR-63** A user can change their password. They must give the current password and type the new one twice.
- **FR-64** The new password must follow FR-4 and be different from the current password.
- **FR-65** A password change ends all other logins. The current browser gets a new cookie and stays logged in.
- **FR-66** The logged-in home page shows a welcome message with the friend, video call and audio call counts, and how many friend requests are waiting.

### 3.8 Themes

- **FR-67** The app has a light theme and a dark theme. A button in the navigation bar switches between them.
- **FR-68** The choice is saved in the browser (`localStorage`). With no saved choice, the app follows the system setting.
- **FR-69** The theme is set before the page is drawn, so the wrong theme never flashes.
- **FR-70** If the browser blocks `localStorage`, the theme still changes for this visit.

### 3.9 Forgot password

- **FR-71** The login page has a "Forgot password?" link to the `/forgot-password` page.
- **FR-72** On that page the user enters their email. The reply is always "If an account exists for this email, we sent a reset link", whether or not the email has an account.
- **FR-73** If the account exists, the backend sends a "Reset your password" email in the background. The email contains a link to `/reset-password?token=…`. If sending fails, the error is only logged.
- **FR-74** The reset link is valid for **30 minutes** and works **only once**.
  Logging out or changing the password also cancels reset links that were not used yet.
- **FR-75** The `/reset-password` page asks for a new password twice (New password, Confirm password). The new password must follow FR-4.
  An invalid, expired or used link gives "Link invalid or expired", with a link to ask for a new one.
- **FR-76** A successful reset saves the new password, ends **all** of the user's logins and closes their call connection, and marks the email as verified (the link proves the user owns the inbox).
- **FR-77** After a reset, the user goes to `/login?reset=1`, which shows "Password changed, you can log in now".

### 3.10 Page titles

- **FR-78** Every page has its own browser tab title, followed by the app name, for example "Friends - AI Video & Audio Chat". The home page shows just "AI Video & Audio Chat".

---

## 4. Non-functional requirements

### 4.1 Security

- **NFR-1** Passwords are stored only as bcrypt hashes. API replies never contain a password or a hash.
- **NFR-2** The login token is a signed JWT (HS256) in an `httpOnly`, `SameSite=Lax` cookie, so JavaScript cannot read it.
- **NFR-3** `JWT_SECRET` must be at least 32 characters, or the backend does not start.
- **NFR-4** Logout, password change and password reset raise `token_version`. All older tokens stop working, including copied ones.
- **NFR-4a** A reset link holds a signed token with its own purpose (`reset`), so it can never be used as a login token or a verify link, and the other way round.
  It carries the user's `token_version`, so it stops working after one use (FR-74).
- **NFR-5** Too many attempts are blocked with `429` and a `Retry-After` header:

  | What | Limit |
  |---|---|
  | Wrong passwords, per account | 5 in 15 min, then the account is locked for 15 min |
  | Wrong passwords, per IP | 30 in 15 min |
  | Wrong current password on "change password" | 5 in 15 min, per user |
  | Resend verification | 1 per email every 2 min, 10 per IP in 15 min |
  | Sign-ups, per IP | 20 in 10 min |
  | Forgot password emails | 1 per email every 2 min, 10 per IP in 15 min |
  | Reset password attempts, per IP | 20 in 15 min |

- **NFR-6** All private endpoints (profile, friends, calls, `/ws`) need a valid login and give `401` without one.
- **NFR-7** "Only friends can call" and "only the receiver can answer a request" are checked on the backend, not just in the browser.
- **NFR-8** The call WebSocket refuses connections from other websites (wrong `Origin`) and connections without a valid login.
- **NFR-9** The size and login of an upload are checked **before** the file is read. The file is saved to disk in 1 MB pieces, never fully in memory.
- **NFR-10** All incoming data is checked with Pydantic schemas. The database is only used through SQLAlchemy, with no raw SQL.
- **NFR-11** Secrets are kept only in `.env` files, which git ignores.

### 4.2 Performance

- **NFR-12** Call video and audio go directly between the browsers. They do not go through the server.
- **NFR-13** Sending emails and making summaries run in the background. The user does not wait for them.
- **NFR-14** Database work in the WebSocket code runs in a worker thread, so one slow query does not block other users.
- **NFR-15** The Whisper model is loaded once and then reused.
- **NFR-16** Timeouts: SMTP 10 seconds, Ollama 300 seconds, ringing 20 seconds (`CALL_TIMEOUT_SECONDS` in `backend/app/services/signaling.py`).
- **NFR-17** Whisper runs on the CPU. The *base* model is used by default. The *small* model is about 4× slower (a 10-minute call takes about 10 minutes).

### 4.3 Privacy

- **NFR-18** Search results and friend requests never show emails. Only friends see each other's email.
- **NFR-19** Searching by part of an email finds nobody. Only the full, exact email finds a user.
- **NFR-20** Call audio and transcripts never leave the computer. Whisper and Ollama run locally.
- **NFR-21** The call recording is deleted right after transcription.
- **NFR-22** Login, resend-verification and forgot-password replies do not reveal which emails have accounts.
  (Sign-up still does; see [A.9](#a9-known-limits).)

### 4.4 Usability

- **NFR-23** The layout works on phones and on desktop screens. On small screens, the navigation bar becomes a menu.
- **NFR-24** Every page shows a loading state and clear error messages. Errors are announced to screen readers (`role="alert"`).
- **NFR-25** Icon-only buttons have text labels (`aria-label`) for screen readers.
- **NFR-26** Messages use plain words, for example "<name> is offline" and "<name> declined the call".
- **NFR-27** The light and dark themes are available on every page.

### 4.5 Testing

- **NFR-28** Every feature has automated tests.
- **NFR-29** The backend has **320 pytest tests**, with **97% code coverage** (`uv run pytest --cov`).
- **NFR-30** The frontend has **41 Playwright end-to-end tests** (`npm run test:e2e`). They run against the production build, not the dev server.
- **NFR-31** A separate, slow AI summary test uses real speech with Whisper and Ollama (`npm run test:summary`). It runs only on request.

---

## 5. External interfaces

### 5.1 User interfaces (pages)

| Page | Who | What it shows |
|---|---|---|
| `/` | Everyone | Logged out: headline, Sign up / Log in, feature cards. Logged in: welcome message, waiting requests, quick links, recent calls. |
| `/signup` | Visitor | Sign-up form, then "Check your email to verify your account". |
| `/login` | Visitor | Login form, "Forgot password?" link, verification and "Password changed" messages, and the resend button. |
| `/forgot-password` | Visitor | Email box and "Send reset link" button. Always shows the same message. |
| `/reset-password` | Visitor | Opened from the reset email: New password and Confirm password. |
| `/friends` | User | My friends (with Video call / Audio call buttons), requests received, requests sent, find people. |
| `/call` | User | The call: videos or avatars, timer, recording notice, controls. After the call: why it ended and the upload status. |
| `/calls` | User | Call history with AI summaries. |
| `/profile` | User | Profile details, counts (Friends, Video calls, Audio calls), edit form, change-password form. |
| Incoming-call popup | User | Shown on any page when a friend calls. |
| Navigation bar | Everyone | Theme switch for everyone. When logged in, also links (Home, Friends, Calls, Profile) and Log out. |

### 5.2 REST API

Base URL in development: `http://localhost:8000`.

| Method | Path | Login | Success | What it does |
|---|---|---|---|---|
| GET | `/health` | No | 200 | Checks that the server runs. |
| POST | `/signup` | No | 201 | Creates an account and sends the verification email. |
| GET | `/verify?token=…` | No | 303 | Verifies the email and redirects to the login page. |
| POST | `/resend-verification` | No | 200 | Sends a new verification email (same reply for every email). |
| POST | `/forgot-password` | No | 200 | Sends a password reset email (same reply for every email). |
| POST | `/reset-password` | No | 200 | Sets a new password from a reset link token; ends all logins. `400` for an invalid, expired or used link. |
| POST | `/login` | No | 200 | Logs in and sets the login cookie. |
| POST | `/logout` | No* | 200 | Logs out everywhere and deletes the cookie. |
| GET | `/profile` | Yes | 200 | My profile, with friend count and video and audio call counts (`video_calls_count`, `audio_calls_count`). |
| PUT | `/profile` | Yes | 200 | Changes my name, bio or city. |
| POST | `/profile/change-password` | Yes | 200 | Changes my password. |
| GET | `/users?search=…` | Yes | 200 | Finds people (names only, with relationship). |
| POST | `/friend-requests` | Yes | 201 | Sends a friend request. |
| GET | `/friend-requests/incoming` | Yes | 200 | Pending requests sent to me. |
| GET | `/friend-requests/outgoing` | Yes | 200 | Pending requests I sent. |
| POST | `/friend-requests/{id}/accept` | Yes | 200 | Accepts a request (receiver only). |
| POST | `/friend-requests/{id}/reject` | Yes | 200 | Rejects a request (receiver only). |
| GET | `/friends` | Yes | 200 | My friends (with email). |
| GET | `/calls` | Yes | 200 | My newest 50 calls, with summaries. |
| POST | `/calls/{id}/audio` | Yes | 202 | Uploads the call recording and starts the summary. |

\* Logout works without a valid login, so it also works after the login has expired.

### 5.3 WebSocket `/ws`

One WebSocket per logged-in user, used to set up calls. Messages are JSON objects with a `type`.

| Direction | Message types |
|---|---|
| Browser → server | `call_request`, `call_accept`, `call_reject`, `hang_up`, `offer`, `answer`, `ice_candidate`, `media_state` |
| Server → browser | `call_ringing`, `incoming_call`, `call_accepted`, `call_rejected`, `call_missed`, `call_ended` (with `record_id`), `call_failed`, `offer`, `answer`, `ice_candidate`, `media_state`, `error` |

Close codes: `1008` = refused (wrong origin or not logged in), `4000` = opened in another tab, `4001` = login expired, logged out, password changed, or password reset.

### 5.4 Other systems

| System | How the app uses it |
|---|---|
| **MySQL** | Stores the four tables: `users`, `friend_requests`, `calls`, `call_summaries` (see [Figure 7](#a7-database)). Missing tables are created when the backend starts. |
| **Email server (SMTP)** | Sends the verification and password reset emails. Settings: `SMTP_HOST`, `SMTP_PORT`, `MAIL_FROM`. **Mailpit is used only in development** (inbox at `http://localhost:8025`). **When the app goes live, a real email service is used instead.** The current code sends plain SMTP without a login, so connecting to a real service will also need a login and an encrypted connection (TLS). |
| **Whisper** (faster-whisper) | Turns call audio into text. Runs on this computer's CPU, using the model folder in `WHISPER_MODEL_PATH`. |
| **Ollama** | Writes the summary from the transcript. Runs on this computer (`OLLAMA_URL`, default `http://localhost:11434`), with the model in `OLLAMA_MODEL`. |
| **STUN server** | The browsers use Google's public STUN server (`stun.l.google.com:19302`) to find their network addresses for WebRTC. No call audio or video is sent to it. |
| **Browser APIs** | Camera and microphone (`getUserMedia`), WebRTC, Web Audio API and MediaRecorder (recording), and `localStorage` (theme). |

---

## 6. Appendix

### A.1 Architecture

![Architecture](../mermaid/images/1-architecture.png)

The browsers talk to FastAPI using REST and a WebSocket. Call video and audio go directly between the browsers.

### A.2 User journey

![User journey](../mermaid/images/2-user-journey.png)

The steps a new user takes, from sign-up to reading a call summary, and how to reset a forgotten password.

### A.3 Sign up and email verification

![Sign up and email verification](../mermaid/images/3-signup-verification.png)

Sign-up, the verification email, and logging in.

### A.4 Call flow

![Call flow](../mermaid/images/4-call-flow.png)

How a call rings, connects and ends, and how it is saved.

### A.5 Friend request

![Friend request](../mermaid/images/5-friend-request.png)

The states of a friend request: pending, accepted or rejected.

### A.6 AI summary

![AI summary](../mermaid/images/6-ai-summary.png)

From the uploaded recording to the summary on the Call history page.

### A.7 Database

![Database](../mermaid/images/7-database.png)

The four tables and how they link.

### A.8 Forgot password

![Forgot password](../mermaid/images/8-forgot-password.png)

Asking for a reset link, and using it once to choose a new password.

### A.9 Known limits

**Security and data** (details in [SECURITY.md](../SECURITY.md)):

- Anyone can sign up with someone else's email. "Email already registered" shows which emails have accounts.
- Each resend creates another valid 24-hour verification link. Old links are not cancelled.
- A friend can call and hang up again and again, which creates many missed calls.
- WebSocket messages have no size or rate limit. The WebRTC setup data is passed on without checking its shape.
- The backend accepts the recording from either person in the call, and checks the file type only by the label the browser sends.
- If the server stops during processing, the audio file can stay on disk. Transcripts are kept in the database with no expiry.
- The cookie uses `SameSite=Lax`, so a page on another `localhost` port counts as the same site (CSRF risk).
- The call WebSocket accepts clients without an `Origin` header (scripts), because they still need the login cookie.

**Before going live** (checklist in [SECURITY.md](../SECURITY.md)):

- Make the cookie `secure` (HTTPS only), read the CORS origin from settings, and turn off the API docs.
- Turn off `RATE_LIMIT_SKIP_LOCALHOST` and `KEEP_DEBUG_RECORDINGS`.
- Set up real client IPs behind a proxy, and keep one server process (or move the in-memory data to shared storage).
- Replace Mailpit with a real email service.

**Calls:**

- Calls are one-to-one only.
- There is no TURN server, so calls may fail to connect on some strict networks (for example, some office or mobile networks).
- The app only records on the caller's side. If the caller's recording or upload fails, the call has no summary.

**AI summary** (details in [backend/app/services/ai/README.md](../backend/app/services/ai/README.md)):

- English only.
- Rare names may be misheard.
- Numbers are sometimes wrong, especially when spoken as words.
- The small summary model can drop a fact, repeat a fact, or add a comment about the transcript.
- The end of a call can be cut off mid-sentence.
- Summaries can differ a little between calls, even for the same words.
