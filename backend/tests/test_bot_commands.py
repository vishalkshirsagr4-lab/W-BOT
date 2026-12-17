import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services.bot import handle_command, parse_reminder


def test_parse_reminder_requires_timezone():
    with pytest.raises(ValueError, match="Include a timezone"):
        parse_reminder("2027-01-01T12:00 submit assignment")


def test_parse_reminder_rejects_past_date():
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    with pytest.raises(ValueError, match="future"):
        parse_reminder(f"{past} submit assignment")


def test_parse_reminder_accepts_future_date():
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    due, body = parse_reminder(f"{future} submit assignment")
    assert body == "submit assignment"
    assert due.tzinfo is not None


class FakeRepository:
    def __init__(self):
        self.notes = []

    def create_note(self, user_id, title, body):
        self.notes.append((user_id, title, body))

    def list_notes(self, user_id, limit=10):
        return [("DBMS", "Normalization")]

    def create_reminder(self, user_id, body, due):
        pass

    def list_reminders(self, user_id, limit=10):
        return [("Study CN", "2027-01-01T12:00:00+00:00")]

    def clear_user_history(self, chat_id, user_id):
        pass


def test_note_command_saves_note():
    repo = FakeRepository()
    reply = asyncio.run(handle_command("/note DBMS | Normalization", "u1", "c1", repo))
    assert reply == "Note saved."
    assert repo.notes == [("u1", "DBMS", "Normalization")]


def test_unknown_command_is_handled():
    reply = asyncio.run(handle_command("/unknown", "u1", "c1", FakeRepository()))
    assert "Unknown command" in reply
