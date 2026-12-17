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
        self.audit_events = []
        self.suspended = set()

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

    def admin_audit(self, actor, action, target="", details=""):
        self.audit_events.append((actor, action, target, details))

    def admin_list_users(self, limit=20):
        return [{"whatsapp_id": "user-2", "display_name": "Learner",
                 "role": "user", "is_suspended": int("user-2" in self.suspended)}]

    def admin_get_user(self, target):
        if target != "user-2":
            return None
        return {"whatsapp_id": target, "display_name": "Learner", "role": "user",
                "is_suspended": int(target in self.suspended), "created_at": "2026-12-17"}

    def admin_set_suspended(self, actor, target, suspended):
        if actor == target:
            raise ValueError("Admins cannot suspend their own account.")
        if target != "user-2":
            return False
        if suspended:
            self.suspended.add(target)
        else:
            self.suspended.discard(target)
        self.audit_events.append((actor, "user_suspended" if suspended else "user_unsuspended", target, ""))
        return True

    def admin_list_audit(self, limit=10):
        return [("admin-1", "user_suspended", "user-2", "2026-12-17")]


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


def test_admin_commands_require_allowlist_authorization():
    repo = FakeRepository()
    reply = asyncio.run(handle_command("/admin-users", "intruder", "c1", repo))
    assert "Access denied" in reply
    assert repo.audit_events[0][1] == "unauthorized_admin_command"


def test_authorized_admin_can_list_and_suspend_users():
    repo = FakeRepository()
    help_text = asyncio.run(handle_command("/admin-help", "admin-1", "c1", repo, True))
    assert "/admin-suspend" in help_text
    users = asyncio.run(handle_command("/admin-users", "admin-1", "c1", repo, True))
    assert "user-2" in users
    suspended = asyncio.run(handle_command("/admin-suspend user-2", "admin-1", "c1", repo, True))
    assert "suspended" in suspended
    assert "SUSPENDED" in asyncio.run(
        handle_command("/admin-user user-2", "admin-1", "c1", repo, True)
    )
    restored = asyncio.run(handle_command("/admin-unsuspend user-2", "admin-1", "c1", repo, True))
    assert "restored" in restored
    assert "user_suspended" in asyncio.run(
        handle_command("/admin-audit", "admin-1", "c1", repo, True)
    )
