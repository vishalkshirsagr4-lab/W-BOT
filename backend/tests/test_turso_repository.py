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

    history_a = repo.get_history("group-1", "user-a")
    history_b = repo.get_history("group-1", "user-b")
    assert [item["content"] for item in history_a] == ["hello", "hi Alice"]
    assert [item["content"] for item in history_b] == ["secret"]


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
    repo.register_identity("user-b", "Bob", "chat-2", False)
    repo.create_study_resource(
        "user-a", "DBMS", "Normalization notes",
        "https://example.org/dbms.pdf", "pdf", "semester 3",
    )
    assert repo.list_study_resources("dbms") == [
        ("Normalization notes", "https://example.org/dbms.pdf", "pdf", "semester 3")
    ]
    assert repo.list_study_resources("Networking") == []
