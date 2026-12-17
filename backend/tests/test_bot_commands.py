import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services.bot import handle_command, parse_reminder, parse_study_resource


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


def test_study_resource_requires_safe_https_url():
    assert parse_study_resource(
        "DBMS | Notes | https://example.org/notes.pdf | pdf"
    ) == ("DBMS", "Notes", "https://example.org/notes.pdf", "pdf")
    with pytest.raises(ValueError, match="HTTPS"):
        parse_study_resource("DBMS | Notes | http://example.org/a | pdf")
    with pytest.raises(ValueError, match="HTTPS"):
        parse_study_resource("DBMS | Notes | https://user:pass@example.org/a | pdf")
    with pytest.raises(ValueError, match="Type"):
        parse_study_resource("DBMS | Notes | https://example.org/a | executable")


class FakeRepository:
    def __init__(self):
        self.notes = []
        self.resources = []

    def create_note(self, user_id, title, body):
        self.notes.append((user_id, title, body))

    def list_notes(self, user_id, limit=10):
        return [("DBMS", "Normalization")]

    def create_study_resource(self, *args):
        self.resources.append(args)

    def list_study_resources(self, subject, limit=10):
        return [("DBMS notes", "https://example.org/dbms.pdf", "pdf", "semester 3")]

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


def test_resource_commands_save_and_find_resources():
    repo = FakeRepository()
    saved = asyncio.run(handle_command(
        "/resource DBMS | Notes | https://example.org/dbms.pdf | pdf",
        "u1", "c1", repo,
    ))
    assert saved == "Study resource shared successfully."
    assert repo.resources == [("u1", "DBMS", "Notes", "https://example.org/dbms.pdf", "pdf")]
    found = asyncio.run(handle_command("/resources DBMS", "u2", "c2", repo))
    assert "DBMS notes" in found
    assert "https://example.org/dbms.pdf" in found


def test_unknown_command_is_handled():
    reply = asyncio.run(handle_command("/unknown", "u1", "c1", FakeRepository()))
    assert "Unknown command" in reply
