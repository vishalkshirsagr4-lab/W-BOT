"""Turso persistence for the WhatsApp gateway."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.database.turso import connect


class BotRepository:
    def _run(self, operation):
        conn = connect()
        try:
            result = operation(conn)
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def register_identity(self, sender_id: str, sender_name: str, chat_id: str, is_group: bool) -> None:
        def operation(conn):
            conn.execute(
                "INSERT OR IGNORE INTO users (id, whatsapp_id, display_name) VALUES (?, ?, ?)",
                (sender_id, sender_id, sender_name[:120]),
            )
            conn.execute(
                "UPDATE users SET display_name = ?, updated_at = CURRENT_TIMESTAMP WHERE whatsapp_id = ?",
                (sender_name[:120], sender_id),
            )
            conn.execute(
                "INSERT OR IGNORE INTO chats (id, chat_type, title) VALUES (?, ?, ?)",
                (chat_id, "group" if is_group else "user", ""),
            )
        self._run(operation)

    def claim_inbound_message(
        self, message_id: str, chat_id: str, sender_id: str, body: str,
        lease_seconds: int = 180,
    ) -> str:
        """Atomically claim a message; return acquired, processing, or completed."""
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        lease_text = (now + timedelta(seconds=lease_seconds)).isoformat()
        def operation(conn):
            cursor = conn.execute(
                """INSERT OR IGNORE INTO message_receipts
                   (external_message_id, chat_id, sender_id, status, lease_until)
                   VALUES (?, ?, ?, 'processing', ?)""",
                (message_id, chat_id, sender_id, lease_text),
            )
            if cursor.rowcount == 1:
                conn.execute(
                    """INSERT OR IGNORE INTO messages
                       (id, chat_id, sender_id, external_message_id, body, direction)
                       VALUES (?, ?, ?, ?, ?, 'inbound')""",
                    (str(uuid4()), chat_id, sender_id, message_id, body),
                )
                return "acquired"
            row = conn.execute(
                "SELECT status, lease_until FROM message_receipts WHERE external_message_id = ?",
                (message_id,),
            ).fetchone()
            if not row:
                return "processing"
            if row[0] == "completed":
                return "completed"
            if row[1] > now_text:
                return "processing"
            reclaimed = conn.execute(
                """UPDATE message_receipts SET lease_until = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE external_message_id = ? AND status = 'processing' AND lease_until <= ?""",
                (lease_text, message_id, now_text),
            )
            return "acquired" if reclaimed.rowcount == 1 else "processing"
        return self._run(operation)

    def complete_inbound_message(
        self, message_id: str, chat_id: str, sender_id: str, response: str,
    ) -> bool:
        def operation(conn):
            cursor = conn.execute(
                """UPDATE message_receipts SET status = 'completed', response_body = ?,
                   updated_at = CURRENT_TIMESTAMP
                   WHERE external_message_id = ? AND status = 'processing'""",
                (response, message_id),
            )
            if cursor.rowcount != 1:
                return False
            if response:
                conn.execute(
                    """INSERT OR IGNORE INTO messages
                       (id, chat_id, sender_id, external_message_id, body, direction)
                       VALUES (?, ?, ?, ?, ?, 'outbound')""",
                    (str(uuid4()), chat_id, sender_id, f"reply:{message_id}", response),
                )
            return True
        return self._run(operation)

    def get_message_response(self, message_id: str) -> str:
        row = self._run(lambda conn: conn.execute(
            """SELECT response_body FROM message_receipts
               WHERE external_message_id = ? AND status = 'completed'""",
            (message_id,),
        ).fetchone())
        return row[0] if row else ""

    def release_message_claim(self, message_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self._run(lambda conn: conn.execute(
            """UPDATE message_receipts SET lease_until = ?, updated_at = CURRENT_TIMESTAMP
               WHERE external_message_id = ? AND status = 'processing'""",
            (now, message_id),
        ))

    def save_inbound(self, message_id: str, chat_id: str, sender_id: str, body: str) -> bool:
        def operation(conn):
            cursor = conn.execute(
                """INSERT OR IGNORE INTO messages
                   (id, chat_id, sender_id, external_message_id, body, direction)
                   VALUES (?, ?, ?, ?, ?, 'inbound')""",
                (str(uuid4()), chat_id, sender_id, message_id, body),
            )
            return cursor.rowcount == 1
        return self._run(operation)

    def get_history(self, chat_id: str, sender_id: str, limit: int = 12) -> list[dict[str, str]]:
        def operation(conn):
            rows = conn.execute(
                """SELECT direction, body FROM messages
                   WHERE chat_id = ? AND sender_id = ? ORDER BY created_at DESC LIMIT ?""",
                (chat_id, sender_id, limit),
            ).fetchall()
            return [
                {"role": "user" if row[0] == "inbound" else "assistant", "content": row[1]}
                for row in reversed(rows)
            ]
        return self._run(operation)

    def save_outbound(self, message_id: str, chat_id: str, sender_id: str, body: str) -> None:
        self._run(lambda conn: conn.execute(
            """INSERT OR IGNORE INTO messages
               (id, chat_id, sender_id, external_message_id, body, direction)
               VALUES (?, ?, ?, ?, ?, 'outbound')""",
            (str(uuid4()), chat_id, sender_id, f"reply:{message_id}", body),
        ))

    def clear_user_history(self, chat_id: str, sender_id: str) -> None:
        self._run(lambda conn: conn.execute(
            "DELETE FROM messages WHERE chat_id = ? AND sender_id = ?",
            (chat_id, sender_id),
        ))

    def create_note(self, sender_id: str, title: str, body: str, action_id: str | None = None) -> None:
        self._run(lambda conn: conn.execute(
            "INSERT OR IGNORE INTO notes (id, user_id, title, body, external_action_id) VALUES (?, ?, ?, ?, ?)",
            (str(uuid4()), sender_id, title[:120], body[:4000], action_id),
        ))

    def list_notes(self, sender_id: str, limit: int = 10) -> list[tuple[str, str]]:
        return self._run(lambda conn: conn.execute(
            "SELECT title, body FROM notes WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
            (sender_id, limit),
        ).fetchall())

    def create_reminder(self, sender_id: str, body: str, due_at: datetime, action_id: str | None = None) -> None:
        due = due_at.astimezone(timezone.utc).isoformat()
        self._run(lambda conn: conn.execute(
            "INSERT OR IGNORE INTO reminders (id, user_id, body, due_at, external_action_id) VALUES (?, ?, ?, ?, ?)",
            (str(uuid4()), sender_id, body[:500], due, action_id),
        ))

    def claim_due_reminders(self, limit: int = 50, max_attempts: int = 5) -> list[dict[str, str]]:
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        stale_before = (now - timedelta(minutes=5)).isoformat()
        def operation(conn):
            conn.execute(
                """UPDATE reminders SET status = 'failed', processing_started_at = NULL,
                   last_error = CASE WHEN last_error = '' THEN 'Delivery lease expired after maximum attempts' ELSE last_error END
                   WHERE status = 'processing' AND processing_started_at <= ? AND attempt_count >= ?""",
                (stale_before, max_attempts),
            )
            rows = conn.execute(
                """SELECT r.id, r.body, u.whatsapp_id, r.attempt_count FROM reminders r
                   JOIN users u ON u.id = r.user_id
                   WHERE r.due_at <= ? AND (
                     r.status = 'pending' OR
                     (r.status = 'processing' AND r.processing_started_at <= ? AND r.attempt_count < ?)
                   )
                   ORDER BY r.due_at LIMIT ?""",
                (now_text, stale_before, max_attempts, max(1, min(limit, 100))),
            ).fetchall()
            claimed = []
            for row in rows:
                cursor = conn.execute(
                    """UPDATE reminders SET status = 'processing',
                       processing_started_at = ?, attempt_count = attempt_count + 1
                       WHERE id = ? AND (
                         status = 'pending' OR
                         (status = 'processing' AND processing_started_at <= ? AND attempt_count < ?)
                       )""",
                    (now_text, row[0], stale_before, max_attempts),
                )
                if cursor.rowcount == 1:
                    claimed.append({
                        "id": row[0], "body": row[1], "whatsapp_id": row[2],
                        "attempt": str(int(row[3]) + 1),
                    })
            return claimed
        return self._run(operation)

    def finish_reminder(self, reminder_id: str, status: str, error: str = "", max_attempts: int = 5) -> bool:
        if status not in {"sent", "failed"}:
            raise ValueError("Invalid reminder status")
        def operation(conn):
            row = conn.execute(
                "SELECT attempt_count FROM reminders WHERE id = ? AND status = 'processing'",
                (reminder_id,),
            ).fetchone()
            if not row:
                return False
            next_status = "sent" if status == "sent" else (
                "pending" if int(row[0]) < max_attempts else "failed"
            )
            return conn.execute(
                """UPDATE reminders SET status = ?, processing_started_at = NULL,
                   last_error = ?
                   WHERE id = ? AND status = 'processing'""",
                (next_status, error[:500], reminder_id),
            ).rowcount == 1
        return self._run(operation)

    def list_reminders(self, sender_id: str, limit: int = 10) -> list[tuple[str, str]]:
        return self._run(lambda conn: conn.execute(
            """SELECT body, due_at FROM reminders
               WHERE user_id = ? AND status = 'pending' ORDER BY due_at LIMIT ?""",
            (sender_id, limit),
        ).fetchall())

    def create_study_resource(
        self, uploader_id: str, subject: str, title: str, url: str,
        resource_type: str = "link", tags: str = "", action_id: str | None = None,
    ) -> None:
        self._run(lambda conn: conn.execute(
            """INSERT OR IGNORE INTO study_resources
               (id, uploader_id, subject, title, resource_url, resource_type, tags, external_action_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid4()), uploader_id, subject[:80], title[:120], url, resource_type, tags[:250], action_id),
        ))

    def list_study_resources(self, subject: str, limit: int = 10) -> list[tuple[str, str, str, str]]:
        return self._run(lambda conn: conn.execute(
            """SELECT title, resource_url, resource_type, tags
               FROM study_resources WHERE lower(subject) = lower(?)
               ORDER BY created_at DESC LIMIT ?""",
            (subject[:80], limit),
        ).fetchall())

    def start_quiz(self, user_id: str) -> dict | None:
        """Resume the active question, or select the next unanswered question."""
        def operation(conn):
            active = conn.execute(
                """SELECT q.id, q.category, q.question, q.option_a, q.option_b,
                          q.option_c, q.option_d
                   FROM quiz_sessions s JOIN quiz_questions q
                     ON q.id = s.current_question_id
                   WHERE s.user_id = ?""", (user_id,)
            ).fetchone()
            if active:
                return self._quiz_question(active)

            row = conn.execute(
                """SELECT q.id, q.category, q.question, q.option_a, q.option_b,
                          q.option_c, q.option_d
                   FROM quiz_questions q
                   WHERE NOT EXISTS (
                     SELECT 1 FROM quiz_attempts a
                     WHERE a.user_id = ? AND a.question_id = q.id
                   )
                   ORDER BY q.category, q.id LIMIT 1""", (user_id,)
            ).fetchone()
            if not row:
                return None
            conn.execute(
                """INSERT INTO quiz_sessions
                   (user_id, current_question_id, score, total_answered)
                   VALUES (?, ?, 0, 0)
                   ON CONFLICT(user_id) DO UPDATE SET
                     current_question_id = excluded.current_question_id,
                     updated_at = CURRENT_TIMESTAMP""",
                (user_id, row[0]),
            )
            return self._quiz_question(row)
        return self._run(operation)

    @staticmethod
    def _quiz_question(row) -> dict:
        return {
            "id": row[0], "category": row[1], "question": row[2],
            "options": {"A": row[3], "B": row[4], "C": row[5], "D": row[6]},
        }

    def answer_quiz(self, user_id: str, selected_option: str) -> dict | None:
        option = selected_option.strip().upper()
        if option not in {"A", "B", "C", "D"}:
            raise ValueError("Choose A, B, C or D.")
        def operation(conn):
            row = conn.execute(
                """SELECT q.id, q.correct_option, q.explanation, s.score, s.total_answered
                   FROM quiz_sessions s JOIN quiz_questions q
                     ON q.id = s.current_question_id
                   WHERE s.user_id = ?""", (user_id,)
            ).fetchone()
            if not row:
                return None
            question_id, correct, explanation, score, total = row
            is_correct = int(option == correct)
            conn.execute(
                """INSERT INTO quiz_attempts
                   (id, user_id, question_id, selected_option, is_correct)
                   VALUES (?, ?, ?, ?, ?)""",
                (str(uuid4()), user_id, question_id, option, is_correct),
            )
            score += is_correct
            total += 1
            conn.execute(
                """UPDATE quiz_sessions SET current_question_id = NULL,
                   score = ?, total_answered = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE user_id = ?""", (score, total, user_id)
            )
            return {
                "correct": bool(is_correct), "correct_option": correct,
                "explanation": explanation, "score": score, "total": total,
            }
        return self._run(operation)

    def quiz_leaderboard(self, limit: int = 10) -> list[tuple[str, int, int]]:
        return self._run(lambda conn: conn.execute(
            """SELECT u.display_name, SUM(a.is_correct) AS score, COUNT(*) AS answered
               FROM quiz_attempts a JOIN users u ON u.id = a.user_id
               GROUP BY a.user_id, u.display_name
               ORDER BY score DESC, answered DESC, u.display_name ASC LIMIT ?""",
            (limit,),
        ).fetchall())

    def subscribe_cricket_alert(self, user_id: str, team_name: str) -> bool:
        team = team_name.strip()[:80]
        if not team:
            raise ValueError("Enter a team name.")
        def operation(conn):
            existing = conn.execute(
                """SELECT id FROM cricket_alert_subscriptions
                   WHERE user_id = ? AND lower(team_name) = lower(?) LIMIT 1""",
                (user_id, team),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE cricket_alert_subscriptions SET active = 1 WHERE id = ?",
                    (existing[0],),
                )
                return False
            conn.execute(
                """INSERT INTO cricket_alert_subscriptions
                   (id, user_id, team_name, active) VALUES (?, ?, ?, 1)""",
                (str(uuid4()), user_id, team),
            )
            return True
        return self._run(operation)

    def list_cricket_alerts(self, user_id: str) -> list[str]:
        return self._run(lambda conn: [
            row[0] for row in conn.execute(
                """SELECT team_name FROM cricket_alert_subscriptions
                   WHERE user_id = ? AND active = 1 ORDER BY team_name""",
                (user_id,),
            ).fetchall()
        ])

    def unsubscribe_cricket_alert(self, user_id: str, team_name: str) -> bool:
        return self._run(lambda conn: conn.execute(
            """UPDATE cricket_alert_subscriptions SET active = 0
               WHERE user_id = ? AND lower(team_name) = lower(?) AND active = 1""",
            (user_id, team_name.strip()),
        ).rowcount == 1)

    def is_user_suspended(self, whatsapp_id: str) -> bool:
        row = self._run(lambda conn: conn.execute(
            "SELECT is_suspended FROM users WHERE whatsapp_id = ?",
            (whatsapp_id,),
        ).fetchone())
        return bool(row[0]) if row else False

    def admin_list_users(self, limit: int = 20) -> list[dict[str, str | int]]:
        safe_limit = max(1, min(int(limit), 50))
        return self._run(lambda conn: [
            {"whatsapp_id": row[0], "display_name": row[1],
             "role": row[2], "is_suspended": int(row[3])}
            for row in conn.execute(
                """SELECT whatsapp_id, display_name, role, is_suspended
                   FROM users ORDER BY created_at DESC LIMIT ?""",
                (safe_limit,),
            ).fetchall()
        ])

    def admin_get_user(self, whatsapp_id: str) -> dict | None:
        row = self._run(lambda conn: conn.execute(
            """SELECT whatsapp_id, display_name, role, is_suspended, created_at
               FROM users WHERE whatsapp_id = ?""",
            (whatsapp_id,),
        ).fetchone())
        if not row:
            return None
        return {"whatsapp_id": row[0], "display_name": row[1], "role": row[2],
                "is_suspended": int(row[3]), "created_at": row[4]}

    def admin_set_suspended(self, actor_id: str, target_id: str, suspended: bool) -> bool:
        if actor_id == target_id:
            raise ValueError("Admins cannot suspend their own account.")
        def operation(conn):
            cursor = conn.execute(
                "UPDATE users SET is_suspended = ?, updated_at = CURRENT_TIMESTAMP WHERE whatsapp_id = ?",
                (int(suspended), target_id),
            )
            if cursor.rowcount != 1:
                return False
            conn.execute(
                """INSERT INTO admin_audit_log
                   (id, actor_whatsapp_id, action, target_whatsapp_id, details)
                   VALUES (?, ?, ?, ?, ?)""",
                (str(uuid4()), actor_id, "user_suspended" if suspended else "user_unsuspended",
                 target_id, "Changed through WhatsApp admin command"),
            )
            return True
        return self._run(operation)

    def admin_audit(self, actor_id: str, action: str, target_id: str = "", details: str = "") -> None:
        self._run(lambda conn: conn.execute(
            """INSERT INTO admin_audit_log
               (id, actor_whatsapp_id, action, target_whatsapp_id, details)
               VALUES (?, ?, ?, ?, ?)""",
            (str(uuid4()), actor_id, action[:80], target_id[:160], details[:500]),
        ))

    def admin_list_audit(self, limit: int = 10) -> list[tuple[str, str, str, str]]:
        safe_limit = max(1, min(int(limit), 50))
        return self._run(lambda conn: conn.execute(
            """SELECT actor_whatsapp_id, action, target_whatsapp_id, created_at
               FROM admin_audit_log ORDER BY created_at DESC, rowid DESC LIMIT ?""",
            (safe_limit,),
        ).fetchall())


repository = BotRepository()
