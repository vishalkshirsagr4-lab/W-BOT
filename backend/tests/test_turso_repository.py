import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import app.database.repository as repository_module
from app.database.repository import BotRepository


@pytest.fixture
def repo(tmp_path, monkeypatch):
    db_path = tmp_path / "bot-test.db"
    migrations = Path(__file__).parents[1] / "migrations"
    connection = sqlite3.connect(db_path)
    for migration in sorted(migrations.glob("*.sql")):
        connection.executescript(migration.read_text(encoding="utf-8"))
    connection.close()
    monkeypatch.setattr(repository_module, "connect", lambda: sqlite3.connect(db_path))
    return BotRepository()


def test_messages_persist_and_history_is_sender_scoped(repo):
    repo.register_identity("user-a", "Alice", "group-1", True)
    repo.register_identity("user-b", "Bob", "group-1", True)
    assert repo.save_inbound("msg-a", "group-1", "user-a", "hello")
    assert repo.save_inbound("msg-b", "group-1", "user-b", "secret")
    repo.save_outbound("msg-a", "group-1", "user-a", "hi Alice")
    assert [item["content"] for item in repo.get_history("group-1", "user-a")] == ["hello", "hi Alice"]
    assert [item["content"] for item in repo.get_history("group-1", "user-b")] == ["secret"]


def test_inbound_message_is_idempotent(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    assert repo.save_inbound("same-id", "chat-1", "user-a", "hello")
    assert not repo.save_inbound("same-id", "chat-1", "user-a", "hello again")


def test_notes_and_reminders_are_user_owned(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    repo.register_identity("user-b", "Bob", "chat-2", False)
    repo.create_note("user-a", "DBMS", "Normalization")
    assert repo.list_notes("user-a") == [("DBMS", "Normalization")]
    assert repo.list_notes("user-b") == []
    due = datetime.now(timezone.utc) - timedelta(minutes=1)
    repo.create_reminder("user-a", "Submit assignment", due)
    claimed = repo.claim_due_reminders()
    assert len(claimed) == 1
    assert claimed[0]["body"] == "Submit assignment"
    assert claimed[0]["whatsapp_id"] == "user-a"
    repo.finish_reminder(claimed[0]["id"], "sent")
    assert repo.list_reminders("user-a") == []


def test_study_resources_are_searchable_and_publicly_listed(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    repo.create_study_resource("user-a", "DBMS", "Normalization notes",
                               "https://example.org/dbms.pdf", "pdf", "semester 3")
    assert repo.list_study_resources("dbms") == [
        ("Normalization notes", "https://example.org/dbms.pdf", "pdf", "semester 3")
    ]
    assert repo.list_study_resources("Networking") == []


def test_quiz_session_resumes_scores_and_populates_leaderboard(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    repo.register_identity("user-b", "Bob", "chat-2", False)

    first = repo.start_quiz("user-a")
    assert first["id"] == "quiz-dbms-001" or first["id"] == "quiz-network-001" or first["id"] == "quiz-python-001"
    resumed = repo.start_quiz("user-a")
    assert resumed["id"] == first["id"]
    assert "correct_option" not in first

    correct_option = {"quiz-python-001": "B", "quiz-dbms-001": "C", "quiz-network-001": "A"}[first["id"]]
    result = repo.answer_quiz("user-a", correct_option)
    assert result["correct"] is True
    assert result["score"] == 1
    assert result["total"] == 1

    next_question = repo.start_quiz("user-a")
    assert next_question is not None
    assert next_question["id"] != first["id"]
    with pytest.raises(ValueError):
        repo.answer_quiz("user-a", "Z")

    # A different user's progress is independent.
    other = repo.start_quiz("user-b")
    assert other is not None
    repo.answer_quiz("user-b", "A")
    board = repo.quiz_leaderboard()
    assert board[0][0] == "Alice"
    assert board[0][1:] == (1, 1)


def test_quiz_requires_active_question_and_valid_answer(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    assert repo.answer_quiz("user-a", "A") is None
    with pytest.raises(ValueError):
        repo.answer_quiz("user-a", "E")


def test_cricket_subscriptions_are_user_scoped_and_can_be_disabled(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    repo.register_identity("user-b", "Bob", "chat-2", False)
    assert repo.subscribe_cricket_alert("user-a", "India") is True
    assert repo.subscribe_cricket_alert("user-a", "india") is False
    assert repo.list_cricket_alerts("user-a") == ["India"]
    assert repo.list_cricket_alerts("user-b") == []
    assert repo.unsubscribe_cricket_alert("user-a", "INDIA") is True
    assert repo.list_cricket_alerts("user-a") == []
    assert repo.subscribe_cricket_alert("user-a", "India") is False
    assert repo.list_cricket_alerts("user-a") == ["India"]


def test_admin_suspension_is_audited_and_reversible(repo):
    repo.register_identity("admin-1", "Admin", "chat-admin", False)
    repo.register_identity("user-1", "Learner", "chat-user", False)
    assert repo.is_user_suspended("user-1") is False
    assert repo.admin_set_suspended("admin-1", "user-1", True) is True
    assert repo.is_user_suspended("user-1") is True
    profile = repo.admin_get_user("user-1")
    assert profile["is_suspended"] == 1
    assert repo.admin_set_suspended("admin-1", "user-1", False) is True
    assert repo.is_user_suspended("user-1") is False
    audit = repo.admin_list_audit()
    assert [row[1] for row in audit] == ["user_unsuspended", "user_suspended"]


def test_admin_cannot_suspend_self_or_unknown_user(repo):
    repo.register_identity("admin-1", "Admin", "chat-admin", False)
    with pytest.raises(ValueError, match="own account"):
        repo.admin_set_suspended("admin-1", "admin-1", True)
    assert repo.admin_set_suspended("admin-1", "missing", True) is False


def test_admin_user_listing_is_limited(repo):
    repo.register_identity("user-1", "Learner", "chat-user", False)
    users = repo.admin_list_users(500)
    assert len(users) == 1
    assert users[0]["whatsapp_id"] == "user-1"


def test_inbound_message_claim_is_idempotent_and_recoverable(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    assert repo.claim_inbound_message("msg-1", "chat-1", "user-a", "hello") == "acquired"
    assert repo.claim_inbound_message("msg-1", "chat-1", "user-a", "hello") == "processing"
    assert repo.complete_inbound_message("msg-1", "chat-1", "user-a", "Hi")
    assert repo.claim_inbound_message("msg-1", "chat-1", "user-a", "hello") == "completed"
    assert repo.get_message_response("msg-1") == "Hi"
    history = repo.get_history("chat-1", "user-a")
    assert [item["content"] for item in history] == ["hello", "Hi"]


def test_failed_message_claim_can_be_retried(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    assert repo.claim_inbound_message("msg-retry", "chat-1", "user-a", "hello") == "acquired"
    repo.release_message_claim("msg-retry")
    assert repo.claim_inbound_message("msg-retry", "chat-1", "user-a", "hello") == "acquired"


def test_command_side_effects_are_idempotent(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    due = datetime.now(timezone.utc) + timedelta(hours=1)
    repo.create_note("user-a", "Title", "Body", "msg-note")
    repo.create_note("user-a", "Title", "Body", "msg-note")
    assert len(repo.list_notes("user-a")) == 1

    repo.create_reminder("user-a", "Call home", due, "msg-reminder")
    repo.create_reminder("user-a", "Call home", due, "msg-reminder")
    assert len(repo.list_reminders("user-a")) == 1

    repo.create_study_resource(
        "user-a", "DBMS", "Notes", "https://example.org/notes", "link", "", "msg-resource"
    )
    repo.create_study_resource(
        "user-a", "DBMS", "Notes", "https://example.org/notes", "link", "", "msg-resource"
    )
    assert len(repo.list_study_resources("DBMS")) == 1


def test_failed_reminders_retry_and_stop_after_max_attempts(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    due = datetime.now(timezone.utc) - timedelta(minutes=1)
    repo.create_reminder("user-a", "Retry this", due)

    for attempt in range(1, 6):
        claimed = repo.claim_due_reminders()
        assert len(claimed) == 1
        assert claimed[0]["attempt"] == str(attempt)
        repo.finish_reminder(claimed[0]["id"], "failed", "temporary send error")

    assert repo.claim_due_reminders() == []
    rows = repo._run(lambda conn: conn.execute(
        "SELECT status, attempt_count, last_error FROM reminders"
    ).fetchall())
    assert rows == [("failed", 5, "temporary send error")]


def test_expired_processing_reminder_lease_is_reclaimed(repo):
    repo.register_identity("user-a", "Alice", "chat-1", False)
    due = datetime.now(timezone.utc) - timedelta(minutes=1)
    repo.create_reminder("user-a", "Recover me", due)
    first = repo.claim_due_reminders()
    assert first[0]["attempt"] == "1"
    repo._run(lambda conn: conn.execute(
        "UPDATE reminders SET processing_started_at = ? WHERE id = ?",
        ((datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(), first[0]["id"]),
    ))
    second = repo.claim_due_reminders()
    assert second[0]["id"] == first[0]["id"]
    assert second[0]["attempt"] == "2"
