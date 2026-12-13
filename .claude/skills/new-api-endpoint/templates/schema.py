# Example schema: app/schemas/note.py
# Pydantic classes describe the data coming in and going out.
from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    """Data the user sends to create a note."""
    text: str = Field(min_length=1, max_length=500)


class NoteOut(BaseModel):
    """Data we send back to the user."""
    id: int
    text: str

    # Lets Pydantic read data straight from a SQLAlchemy object
    model_config = {"from_attributes": True}
