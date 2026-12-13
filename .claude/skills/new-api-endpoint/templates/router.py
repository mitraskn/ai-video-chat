# Example router: app/routers/notes.py
# Endpoints stay thin: check input → call service → return result.
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.note import NoteCreate, NoteOut
from app.services import note as note_service
from app.services.auth import get_current_user  # makes the endpoint require login

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post("/", response_model=NoteOut, status_code=201)
def create_note(data: NoteCreate, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return note_service.create_note(db, user.id, data)


@router.get("/{note_id}", response_model=NoteOut)
def read_note(note_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    note = note_service.get_note(db, user.id, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return note
