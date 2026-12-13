# Workflow diagrams

Diagrams of how the AI Video & Audio Chat app works, drawn from the real code.
They use standard Mermaid syntax, so they show on GitHub and in VS Code's Markdown preview.
PNG copies of every diagram are in [mermaid/images/](images/).

## 1. Architecture

```mermaid
flowchart LR
    A["Browser A<br/>Next.js app"]
    B["Browser B<br/>Next.js app"]

    subgraph Server["Backend server"]
        API["FastAPI<br/>REST API + WebSocket /ws"]
        W["Whisper<br/>speech to text"]
        O["Ollama<br/>local AI model"]
    end

    DB[("MySQL<br/>via SQLAlchemy")]
    M["Mailpit<br/>test email inbox (SMTP)"]

    A -- "REST + WebSocket" --> API
    B -- "REST + WebSocket" --> API
    API -- "email" --> M
    API --> DB
    API -- "call audio" --> W
    W -- "transcript" --> O
    A <-. "WebRTC video and audio<br/>browser to browser" .-> B
```

The browsers talk to FastAPI using REST (sign up, friends, call history) and a WebSocket (setting up calls).
The video and audio of a call go directly between the two browsers using WebRTC, not through the server.
After a call, FastAPI uses Whisper and Ollama on the same computer to write the summary, and saves everything in MySQL.

## 2. User journey

```mermaid
journey
    title A new user from sign up to reading a call summary
    section Sign up
      Fill in the form: 4: User
      Told to check email: 3: User
    section Verify email
      Open the email: 3: User
      Click verify link: 4: User
    section Log in
      Log in: 5: User
    section Add friend
      Search for a person: 4: User
      Send request: 4: User
      Wait for accept: 2: User
    section Call
      Start a call: 4: User
      Talk face to face: 5: User
      Hang up: 5: User
    section Read summary
      Wait for processing: 2: User
      Read the summary: 5: User
    section Forgot password
      Ask for a reset link: 3: User
      Open the email: 3: User
      Choose a new password: 4: User
```

Each step is scored from 1 (frustrating) to 5 (pleasant) from the user's point of view.
The lowest scores are the waiting steps: waiting for a friend to accept and waiting for the AI summary.
The last section only happens when a user forgets their password (see [8. Forgot password](#8-forgot-password)).
These are the best places to improve the experience.

## 3. Sign up and email verification

```mermaid
sequenceDiagram
    actor U as User
    participant F as Browser (Next.js)
    participant API as FastAPI
    participant DB as MySQL
    participant M as Mailpit

    U->>F: Fill in the sign up form
    F->>API: POST /signup
    API->>API: Check sign ups per IP limit
    API->>DB: Save user (is_verified = false)
    API-->>F: 201 Created
    API-)M: Send verification email (background task, SMTP)
    U->>M: Open the email
    U->>API: Click link GET /verify?token=...
    API->>DB: Set is_verified = true
    API-->>U: 303 redirect to /login?verified=1
    U->>F: Log in
    F->>API: POST /login
    alt email is verified
        API-->>F: 200 OK + login cookie
    else email not verified yet
        API-->>F: 403 Please verify your email first
        Note over F,API: Ask for a new email with<br/>POST /resend-verification
    end
```

After sign up, the user is saved as not verified and a link is emailed to them (Mailpit catches it in development).
The link holds a signed token that works for 24 hours. Opening it marks the user as verified and sends them to the login page.
Only verified users can log in.

## 4. Call flow

```mermaid
sequenceDiagram
    participant A as Caller browser
    participant S as FastAPI WebSocket /ws
    participant DB as MySQL
    participant B as Callee browser

    A->>S: call_request (to, call_type)
    S->>DB: Are they friends?
    DB-->>S: Yes
    S-->>A: call_ringing
    S-->>B: incoming_call
    alt callee accepts
        B->>S: call_accept
        S-->>A: call_accepted
        A->>S: offer
        S-->>B: offer
        B->>S: answer
        S-->>A: answer
        A->>S: ice_candidate
        S-->>B: ice_candidate
        B->>S: ice_candidate
        S-->>A: ice_candidate
        A<<->>B: Video and audio, directly browser to browser (WebRTC)
        A->>S: hang_up
        S->>DB: Save call (status completed, duration)
        S-->>A: call_ended (record_id)
        S-->>B: call_ended (record_id)
    else callee rejects
        B->>S: call_reject
        S->>DB: Save call (status rejected)
        S-->>A: call_rejected
    else no answer after 20 seconds
        S->>DB: Save call (status missed)
        S-->>A: call_missed
        S-->>B: call_ended
    end
```

The WebSocket server only lets friends call each other, then passes the WebRTC setup messages (offer, answer, ICE candidates) between the two browsers.
Once connected, the video and audio go directly between the browsers.
When the call ends in any way, one row is saved in the calls table, and its record_id is sent to the browsers so they can upload the audio.

## 5. Friend request

```mermaid
stateDiagram-v2
    [*] --> pending: Sender sends a request
    pending --> accepted: Receiver accepts
    pending --> rejected: Receiver rejects
    accepted --> [*]
    rejected --> [*]

    note right of accepted
        The two users are now friends
        and can call each other.
    end note

    note right of rejected
        This does not block a new request.
        Sending again creates a new pending row.
    end note
```

A friend request starts as pending and only the receiver can accept or reject it.
Two users are friends when an accepted request exists between them, whoever sent it.
A rejected request is final, but the sender can send a new request later.

## 6. AI summary

```mermaid
flowchart TD
    A["Call ends<br/>browser gets record_id"] --> B["Browser uploads the mixed audio<br/>POST /calls/{id}/audio"]
    B --> C["FastAPI saves the file<br/>call_summaries row: processing<br/>replies 202 Accepted"]
    C --> D["Background task:<br/>Whisper turns speech into text"]
    D --> E{"Any speech?"}
    E -- "No" --> F["Summary: No speech was detected"]
    E -- "Yes" --> G["Ollama summarizes the transcript"]
    F --> H["Save status done"]
    G --> H
    D -. "error" .-> X["Save status failed + error"]
    G -. "error" .-> X
    H --> I["Delete the audio file"]
    X --> I
    I --> J["GET /calls returns the summary<br/>shown on the Call history page"]
```

During the call, the browser records both people's audio into one file and uploads it when the call ends.
In the background, Whisper writes the transcript and Ollama summarizes it; the result (or the error) is saved and the recording is deleted for privacy.
The Call history page shows the summary as processing, done, or failed.

## 7. Database

```mermaid
erDiagram
    users ||--o{ friend_requests : "sends (sender_id)"
    users ||--o{ friend_requests : "receives (receiver_id)"
    users ||--o{ calls : "makes (caller_id)"
    users ||--o{ calls : "receives (callee_id)"
    calls ||--o| call_summaries : "has"

    users {
        int id PK
        string name
        string email UK
        string password_hash
        boolean is_verified
        int token_version
        string bio
        string city
        datetime created_at
    }

    friend_requests {
        int id PK
        int sender_id FK
        int receiver_id FK
        string status "pending, accepted or rejected"
        datetime created_at
    }

    calls {
        int id PK
        int caller_id FK
        int callee_id FK
        string call_type "video or audio"
        string status "completed, rejected or missed"
        datetime started_at
        datetime ended_at
        int duration_seconds
    }

    call_summaries {
        int id PK
        int call_id FK "unique"
        string status "processing, done or failed"
        text transcript
        text summary
        string error
        datetime created_at
        datetime updated_at
    }
```

There are four tables. Each friend request and each call links to two users, which is why there are two lines from users to each of those tables.
Each call has at most one AI summary (call_id is unique in call_summaries).
Passwords are stored only as bcrypt hashes.

## 8. Forgot password

```mermaid
sequenceDiagram
    actor U as User
    participant F as Browser (Next.js)
    participant API as FastAPI
    participant DB as MySQL
    participant M as Mailpit

    U->>F: Login page, click "Forgot password?"
    U->>F: Enter email on /forgot-password
    F->>API: POST /forgot-password
    API->>API: Check limits (per email, per IP)
    API->>DB: Find user by email
    API-->>F: 200 "If an account exists for this email, we sent a reset link"
    opt account exists
        API-)M: Send reset email (background task, SMTP)
    end
    U->>M: Open the email
    U->>F: Click link /reset-password?token=...
    U->>F: Type new password twice
    F->>API: POST /reset-password (token, new password)
    API->>API: Check reset attempts per IP limit
    API->>DB: Check token (signature, 30 min, purpose, token_version)
    alt link valid and password follows the rules
        API->>DB: Save new password hash, token_version + 1, is_verified = true
        API-->>F: 200 Password changed
        F-->>U: Go to /login?reset=1 "Password changed, you can log in now"
    else link invalid, expired or already used
        API-->>F: 400 Link invalid or expired
        F-->>U: Show error and "Ask for a new link"
    end
```

The reply to "forgot password" is the same for every email, so nobody can find out which emails have accounts.
The reset link holds a signed token that works for 30 minutes. It also holds the user's `token_version`.
A successful reset raises `token_version`, which ends every old login and makes the same link stop working, so it can be used only once.
