# Example model: app/models/note.py
# A SQLAlchemy class = one MySQL table.
from sqlalchemy import Column, ForeignKey, Integer, String

from app.database import Base


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    text = Column(String(500), nullable=False)
    # Which user owns this note (links to the users table)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
