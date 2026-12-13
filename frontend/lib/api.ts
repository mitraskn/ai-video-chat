// All calls to the backend API live here.
// The backend URL comes from .env.local (NEXT_PUBLIC_API_URL), never hard-coded.
const API_URL = process.env.NEXT_PUBLIC_API_URL;

export type User = {
  id: number;
  name: string;
  email: string;
  is_verified: boolean;
};

// Your own profile (GET/PUT /profile): User plus profile details and counts
export type Profile = User & {
  bio: string | null;
  city: string | null;
  created_at: string; // ISO date in UTC
  friends_count: number;
  video_calls_count: number;
  audio_calls_count: number;
};

// Only the fields that are sent get changed; "" clears bio or city
export type ProfileChanges = {
  name?: string;
  bio?: string;
  city?: string;
};

// An error that remembers the HTTP status, so pages can react to e.g. 401.
export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

// FastAPI sends errors as { detail: "text" } or, for 422 validation errors,
// { detail: [{ loc: [..., "password"], msg: "..." }, ...] }. Turn both into one readable text.
function errorMessage(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((err: { loc?: unknown[]; msg?: string }) => {
        const field = err.loc?.[err.loc.length - 1];
        return field ? `${field}: ${err.msg}` : err.msg;
      })
      .join(". ");
  }
  return fallback;
}

// Shared helper: sends the request with the login cookie and handles errors.
async function request<T>(path: string, options: RequestInit, fallbackError: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...options,
      credentials: "include", // send (and accept) the httpOnly login cookie
      headers: { "Content-Type": "application/json", ...options.headers },
    });
  } catch {
    // fetch itself only fails when the server can't be reached at all
    throw new ApiError("Could not reach the server. Is the backend running?", 0);
  }

  const body = await res.json().catch(() => null); // some responses may have no JSON
  if (!res.ok) {
    throw new ApiError(errorMessage(body, fallbackError), res.status);
  }
  return body as T;
}

export function signup(name: string, email: string, password: string): Promise<User> {
  return request<User>(
    "/signup",
    { method: "POST", body: JSON.stringify({ name, email, password }) },
    "Could not sign up",
  );
}

export function login(email: string, password: string): Promise<User> {
  return request<User>(
    "/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    "Could not log in",
  );
}

// Asks for a new verification email. The backend always answers with the same
// message (so nobody can tell which emails exist); we return that message.
export async function resendVerification(email: string): Promise<string> {
  const body = await request<{ detail: string }>(
    "/resend-verification",
    { method: "POST", body: JSON.stringify({ email }) },
    "Could not resend the verification email",
  );
  return body.detail;
}

// Asks for a password reset email. Like resendVerification, the backend always
// answers with the same message (so nobody can tell which emails exist).
export async function forgotPassword(email: string): Promise<string> {
  const body = await request<{ detail: string }>(
    "/forgot-password",
    { method: "POST", body: JSON.stringify({ email }) },
    "Could not send the reset email",
  );
  return body.detail;
}

// Sets a new password using the token from the reset email link.
export async function resetPassword(token: string, newPassword: string): Promise<void> {
  await request(
    "/reset-password",
    { method: "POST", body: JSON.stringify({ token, new_password: newPassword }) },
    "Could not reset the password",
  );
}

export async function logout(): Promise<void> {
  await request("/logout", { method: "POST" }, "Could not log out");
}

export function getProfile(): Promise<Profile> {
  return request<Profile>("/profile", { method: "GET" }, "Could not load profile");
}

export function updateProfile(changes: ProfileChanges): Promise<Profile> {
  return request<Profile>(
    "/profile",
    { method: "PUT", body: JSON.stringify(changes) },
    "Could not save profile",
  );
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await request(
    "/profile/change-password",
    {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    },
    "Could not change password",
  );
}

// ---------- Friends ----------

// How I am connected to another user (matches the backend)
export type Relationship = "none" | "request_sent" | "request_received" | "friends";

// Someone you are NOT friends with: name only (the backend never sends their email)
export type PersonName = { id: number; name: string };

// A friend: friends can see each other's email
export type Friend = PersonName & { email: string };

// A search result in "Find people"
export type Person = PersonName & { relationship: Relationship };

export type FriendRequest = {
  id: number;
  sender: PersonName;
  receiver_id: number;
  receiver: PersonName;
  status: string;
  created_at: string;
};

export function searchUsers(search: string): Promise<Person[]> {
  // URLSearchParams safely encodes spaces, @, & ... in the search text
  const query = new URLSearchParams({ search }).toString();
  return request<Person[]>(`/users?${query}`, { method: "GET" }, "Could not load users");
}

export function sendFriendRequest(receiverId: number): Promise<FriendRequest> {
  return request<FriendRequest>(
    "/friend-requests",
    { method: "POST", body: JSON.stringify({ receiver_id: receiverId }) },
    "Could not send friend request",
  );
}

export function getIncomingRequests(): Promise<FriendRequest[]> {
  return request<FriendRequest[]>(
    "/friend-requests/incoming",
    { method: "GET" },
    "Could not load friend requests",
  );
}

// Requests I sent that are still waiting for an answer
export function getOutgoingRequests(): Promise<FriendRequest[]> {
  return request<FriendRequest[]>(
    "/friend-requests/outgoing",
    { method: "GET" },
    "Could not load sent requests",
  );
}

export function acceptFriendRequest(requestId: number): Promise<FriendRequest> {
  return request<FriendRequest>(
    `/friend-requests/${requestId}/accept`,
    { method: "POST" },
    "Could not accept friend request",
  );
}

export function rejectFriendRequest(requestId: number): Promise<FriendRequest> {
  return request<FriendRequest>(
    `/friend-requests/${requestId}/reject`,
    { method: "POST" },
    "Could not reject friend request",
  );
}

export function getFriends(): Promise<Friend[]> {
  return request<Friend[]>("/friends", { method: "GET" }, "Could not load friends");
}

// ---------- Calls ----------

export type CallRecord = {
  id: number;
  other_user: Friend;
  direction: "outgoing" | "incoming";
  call_type: "video" | "audio";
  status: "completed" | "rejected" | "missed";
  started_at: string; // ISO date in UTC
  ended_at: string;
  duration_seconds: number;
  summary_status: "processing" | "done" | "failed" | null; // null = no recording
  summary: string | null;
};

export function getCalls(): Promise<CallRecord[]> {
  return request<CallRecord[]>("/calls", { method: "GET" }, "Could not load your calls");
}

// Upload the call recording for the AI summary.
// Not using request(): a file upload must NOT have the JSON Content-Type header
// (the browser sets the right multipart header itself for FormData).
export async function uploadCallAudio(callId: number, audio: Blob): Promise<void> {
  const form = new FormData();
  form.append("audio", audio, `call-${callId}.webm`);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/calls/${callId}/audio`, {
      method: "POST",
      body: form,
      credentials: "include",
    });
  } catch {
    throw new ApiError("Could not reach the server. Is the backend running?", 0);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(errorMessage(body, "Could not upload the recording"), res.status);
  }
}
