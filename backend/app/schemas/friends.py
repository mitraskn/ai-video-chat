# Shapes of the friends data going in and out.
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

# How I am connected to another user
Relationship = Literal["none", "request_sent", "request_received", "friends"]


class PersonName(BaseModel):
    """What ANYONE can see about another user: no email (privacy).

    Used in search results and friend requests: you don't get someone's email
    just because you found them or they sent you a request.
    """

    id: int
    name: str

    model_config = {"from_attributes": True}


class PublicUser(PersonName):
    """What FRIENDS can see about each other (friends list, call history): with email."""

    email: str


class PersonOut(PersonName):
    """A user in the "Find people" list, plus my relationship with them (no email)."""

    relationship: Relationship


class FriendRequestCreate(BaseModel):
    """Data the user sends to send a friend request."""

    receiver_id: int


class FriendRequestOut(BaseModel):
    """A friend request, with the sender's and receiver's name (no email: not friends yet)."""

    id: int
    sender: PersonName
    receiver_id: int
    receiver: PersonName
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
