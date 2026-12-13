// Example function to add to lib/api.ts
// The backend URL comes from .env.local, never hard-coded.
const API_URL = process.env.NEXT_PUBLIC_API_URL;

export type Note = { id: number; text: string };

export async function getNotes(): Promise<Note[]> {
  const res = await fetch(`${API_URL}/notes/`, {
    credentials: "include", // send the login cookie
  });
  if (!res.ok) {
    throw new Error("Could not load notes");
  }
  return res.json();
}
