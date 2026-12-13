# Deletes the fake users made by the tests (emails like "e2e-...@example.com")
# and everything linked to them: friend requests, calls, AI summaries, and any
# recording files left over for those calls.
#
# Run from inside backend/:
#   uv run python -m scripts.cleanup_test_users          ← dry run: only SHOWS what would go
#   uv run python -m scripts.cleanup_test_users --yes    ← really deletes it
#
# Everything is deleted in ONE transaction: if anything fails, nothing is deleted.
import sys
from dataclasses import dataclass, field
from typing import Callable

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.call_summary import CallSummary
from app.models.friend_request import FriendRequest
from app.models.user import User
from app.services import calls as calls_service

EMAIL_START = "e2e-"
EMAIL_END = "@example.com"
EXAMPLES_SHOWN = 5


@dataclass
class TestData:
    """The ids of everything that belongs to the test users."""

    user_ids: list[int] = field(default_factory=list)
    example_emails: list[str] = field(default_factory=list)
    friend_request_ids: list[int] = field(default_factory=list)
    call_ids: list[int] = field(default_factory=list)
    summary_ids: list[int] = field(default_factory=list)


def find_test_data(db: Session) -> TestData:
    """Find the test users (start AND end of the email must match) and their data."""
    # autoescape=True: "_" and "%" are normal characters here, not SQL wildcards
    users = (
        db.query(User)
        .filter(User.email.startswith(EMAIL_START, autoescape=True))
        .filter(User.email.endswith(EMAIL_END, autoescape=True))
        .order_by(User.id)
        .all()
    )
    data = TestData(
        user_ids=[u.id for u in users],
        example_emails=[u.email for u in users[:EXAMPLES_SHOWN]],
    )
    if not data.user_ids:
        return data

    ids = data.user_ids
    data.friend_request_ids = [
        r.id
        for r in db.query(FriendRequest.id).filter(
            or_(FriendRequest.sender_id.in_(ids), FriendRequest.receiver_id.in_(ids))
        )
    ]
    data.call_ids = [c.id for c in db.query(Call.id).filter(or_(Call.caller_id.in_(ids), Call.callee_id.in_(ids)))]
    if data.call_ids:
        data.summary_ids = [s.id for s in db.query(CallSummary.id).filter(CallSummary.call_id.in_(data.call_ids))]
    return data


def leftover_audio_files(call_ids: list[int]) -> list:
    """Recording files still on disk for these calls (normally deleted after transcription)."""
    files = []
    for call_id in call_ids:
        for name in (f"call-{call_id}.webm", f"call-{call_id}.webm.part"):
            path = calls_service.UPLOAD_DIR / name
            if path.exists():
                files.append(path)
    return files


def delete_test_data(db: Session, data: TestData) -> None:
    """Delete it all in one transaction (children first, so no link points to a deleted row)."""
    try:
        if data.summary_ids:
            db.query(CallSummary).filter(CallSummary.id.in_(data.summary_ids)).delete(synchronize_session=False)
        if data.call_ids:
            db.query(Call).filter(Call.id.in_(data.call_ids)).delete(synchronize_session=False)
        if data.friend_request_ids:
            db.query(FriendRequest).filter(FriendRequest.id.in_(data.friend_request_ids)).delete(
                synchronize_session=False
            )
        if data.user_ids:
            db.query(User).filter(User.id.in_(data.user_ids)).delete(synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()  # nothing is deleted
        raise


def report(data: TestData, files: list, deleted: bool) -> None:
    verb = "Deleted" if deleted else "Would delete"
    print(f"{verb}:")
    print(f"  test users       {len(data.user_ids)}")
    print(f"  friend requests  {len(data.friend_request_ids)}")
    print(f"  calls            {len(data.call_ids)}")
    print(f"  AI summaries     {len(data.summary_ids)}")
    print(f"  recording files  {len(files)}")
    if data.example_emails:
        more = len(data.user_ids) - len(data.example_emails)
        print("  e.g. " + ", ".join(data.example_emails) + (f" (+{more} more)" if more > 0 else ""))


def main(args: list[str], session_factory: Callable[[], Session]) -> int:
    really_delete = "--yes" in args
    with session_factory() as db:
        data = find_test_data(db)
        files = leftover_audio_files(data.call_ids)
        if not data.user_ids:
            print(f"Nothing to do: no users with emails like {EMAIL_START}...{EMAIL_END}")
            return 0
        if not really_delete:
            report(data, files, deleted=False)
            print("\nDry run: nothing was deleted. Run again with --yes to delete.")
            return 0
        delete_test_data(db, data)
    # Only after the database delete worked
    for path in files:
        path.unlink(missing_ok=True)
    report(data, files, deleted=True)
    return 0


if __name__ == "__main__":
    # Imported here so the tests can import this file without the real database
    from app.database import SessionLocal

    sys.exit(main(sys.argv[1:], SessionLocal))
