// Example page: app/notes/page.tsx → shows at /notes
"use client"; // needed because we use useState/useEffect

import { useEffect, useState } from "react";
import NoteCard from "@/components/NoteCard";
import { getNotes, Note } from "@/lib/api";

export default function NotesPage() {
  const [notes, setNotes] = useState<Note[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Load the notes once when the page opens
  useEffect(() => {
    getNotes()
      .then(setNotes)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="p-4">Loading...</p>;
  if (error) return <p className="p-4 text-red-600">{error}</p>;

  return (
    <main className="space-y-2 p-4">
      <h1 className="text-xl font-bold">My Notes</h1>
      {notes.map((note) => (
        <NoteCard key={note.id} text={note.text} />
      ))}
    </main>
  );
}
