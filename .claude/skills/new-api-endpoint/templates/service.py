# Example service: app/services/note.py
# The logic lives here, not in the router.
from sqlalchemy.orm import Session

from app.models.note import Note
from app.schemas.note import NoteCreate


def create_note(db: Session, owner_id: int, data: NoteCreate) -> Note:
    note = Note(text=data.text, owner_id=owner_id)
    db.add(note)
    db.commit()
    db.refresh(note)  # reload so note.id is filled in
    return note


def get_note(db: Session, owner_id: int, note_id: int) -> Note | None:
    # Filter by owner_id too, so users only see their own notes
    return db.query(Note).filter(Note.id == note_id, Note.owner_id == owner_id).first()
