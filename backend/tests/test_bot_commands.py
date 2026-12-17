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
        self.question = {
            "id": "q1", "category": "DBMS", "question": "Which SQL command reads data?",
            "options": {"A": "INSERT", "B": "UPDATE", "C": "SELECT", "D": "DELETE"},
        }
        self.answered = False
        self.cricket_teams = []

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

    def start_quiz(self, user_id):
        return None if self.answered else self.question

    def answer_quiz(self, user_id, option):
        if option not in {"A", "B", "C", "D"}:
            raise ValueError()
        if self.answered:
            return None
        self.answered = True
        return {
            "correct": option == "C", "correct_option": "C",
            "explanation": "SELECT retrieves rows.", "score": int(option == "C"), "total": 1,
        }

    def quiz_leaderboard(self, limit=10):
        return [("Alice", 1, 1)]

    def subscribe_cricket_alert(self, user_id, team):
        if team.lower() in [item.lower() for item in self.cricket_teams]:
            return False
        self.cricket_teams.append(team)
        return True

    def list_cricket_alerts(self, user_id):
        return self.cricket_teams

    def unsubscribe_cricket_alert(self, user_id, team):
        before = len(self.cricket_teams)
        self.cricket_teams = [item for item in self.cricket_teams if item.lower() != team.lower()]
        return len(self.cricket_teams) != before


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


def test_quiz_commands_start_answer_and_show_leaderboard():
    repo = FakeRepository()
    question = asyncio.run(handle_command("/quiz", "u1", "c1", repo))
    assert "Which SQL command reads data?" in question
    feedback = asyncio.run(handle_command("/answer C", "u1", "c1", repo))
    assert "Correct" in feedback
    assert "1/1" in feedback
    board = asyncio.run(handle_command("/leaderboard", "u1", "c1", repo))
    assert "Alice" in board


def test_answer_without_active_quiz_is_explained():
    repo = FakeRepository()
    repo.answered = True
    reply = asyncio.run(handle_command("/answer B", "u1", "c1", repo))
    assert "don't have an active question" in reply


def test_unknown_command_is_handled():
    reply = asyncio.run(handle_command("/unknown", "u1", "c1", FakeRepository()))
    assert "Unknown command" in reply


def test_cricket_subscription_commands():
    repo = FakeRepository()
    saved = asyncio.run(handle_command("/cricket-alert India", "u1", "c1", repo))
    assert "subscription saved" in saved
    assert "automatic match notifications are not enabled yet" in saved
    listing = asyncio.run(handle_command("/cricket-alerts", "u1", "c1", repo))
    assert "India" in listing
    removed = asyncio.run(handle_command("/cricket-unalert India", "u1", "c1", repo))
    assert "disabled" in removed
    assert "no cricket subscriptions" in asyncio.run(
        handle_command("/cricket-alerts", "u1", "c1", repo)
    )
