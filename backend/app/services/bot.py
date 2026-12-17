"""Command handling shared by the WhatsApp message endpoint."""
from __future__ import annotations

import asyncio
import random
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlsplit

from app.services.legacy_features import handle_utility_command

HELP = (
    "W-BOT commands\n"
    "/help — show commands\n"
    "/ping — check the bot\n"
    "/note title | details — save a private note\n"
    "/notes — list your saved notes\n"
    "/resource subject | title | https://link | pdf — share a study resource\n"
    "/resources subject — find shared study resources\n"
    "/remind YYYY-MM-DDTHH:MM+05:30 text — create a reminder\n"
    "/reminders — list your reminders\n"
    "/clear — clear your messages in this chat\n"
    "/study question — explain a study topic\n"
    "/explain topic — explain any topic simply\n"
    "/quiz — start or resume your quiz\n"
    "/answer B — submit your answer\n"
    "/leaderboard — show top quiz scores\n"
    "/cricket-alert team — subscribe to team updates\n"
    "/cricket-alerts — list your subscriptions\n"
    "/cricket-unalert team — unsubscribe from updates\n"
    "/admin-help — admin commands (allowlisted IDs only)\n"
    "/calc expression — safe arithmetic calculator\n"
    "/convert 10 km mi — unit conversion\n"
    "/weather city — current weather (needs WEATHER_API_KEY)\n"
    "/cricket or /score India — live cricket (needs CRICKET_API_KEY)\n"
    "/time, /date, /joke, /quote, /motivate\n"
    "Or just send a message to chat with the AI."
)

JOKES = (
    "Why did the programmer quit their job? They didn't get arrays.",
    "Why do Java developers wear glasses? Because they don't C#.",
    "A SQL query walks into a bar and asks: can I join you?",
)


def parse_reminder(value: str) -> tuple[datetime, str]:
    timestamp, separator, body = value.strip().partition(" ")
    if not separator or not body.strip():
        raise ValueError("Use /remind YYYY-MM-DDTHH:MM+05:30 reminder text")
    try:
        due = datetime.fromisoformat(timestamp)
    except ValueError as exc:
        raise ValueError("Invalid date. Use ISO format, e.g. 2026-12-18T17:00+05:30") from exc
    if due.tzinfo is None:
        raise ValueError("Include a timezone such as +05:30 or Z.")
    if due <= datetime.now(timezone.utc):
        raise ValueError("The reminder time must be in the future.")
    return due, body.strip()


def parse_study_resource(argument: str) -> tuple[str, str, str, str]:
    parts = [part.strip() for part in argument.split("|")]
    if len(parts) != 4 or not all(parts):
        raise ValueError("Usage: /resource subject | title | https://link | note/pdf/pyq/video/link")
    subject, title, url, resource_type = parts
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Please provide a valid HTTPS link.")
    if resource_type.lower() not in {"note", "pdf", "pyq", "video", "link"}:
        raise ValueError("Type must be note, pdf, pyq, video, or link.")
    return subject, title, url, resource_type.lower()


def _format_question(question: dict) -> str:
    options = "\n".join(f"{key}) {value}" for key, value in question["options"].items())
    return f"🧠 {question['category']} quiz\n\n{question['question']}\n{options}\n\nReply with /answer A, /answer B, /answer C or /answer D."


async def handle_command(text: str, sender_id: str, chat_id: str, repo, admin_authorized: bool = False, message_id: str = "") -> Optional[str]:
    command, _, argument = text.strip().partition(" ")
    command = command.lower()

    if not command.startswith("/"):
        return None
    if command.startswith("/admin"):
        if not admin_authorized:
            try:
                await asyncio.to_thread(repo.admin_audit, sender_id, "unauthorized_admin_command", "", command)
            except Exception:
                pass
            return "Access denied. This command is restricted to authorized administrators."
        if command in {"/admin-help"}:
            return (
                "Admin commands (restricted):\\n"
                "/admin-users — list recent users\\n"
                "/admin-user WHATSAPP_ID — inspect one user\\n"
                "/admin-suspend WHATSAPP_ID — suspend a user\\n"
                "/admin-unsuspend WHATSAPP_ID — restore access\\n"
                "/admin-audit — view recent admin actions"
            )
        if command == "/admin-users":
            await asyncio.to_thread(repo.admin_audit, sender_id, "list_users")
            users = await asyncio.to_thread(repo.admin_list_users, 15)
            if not users:
                return "No registered users."
            return "Registered users:\\n" + "\\n".join(
                f"• {item['display_name'] or 'User'} — {item['whatsapp_id']} — "
                f"{'SUSPENDED' if item['is_suspended'] else 'active'}"
                for item in users
            )
        if command == "/admin-user":
            target = argument.strip()
            if not target:
                return "Usage: /admin-user WHATSAPP_ID"
            await asyncio.to_thread(repo.admin_audit, sender_id, "inspect_user", target)
            item = await asyncio.to_thread(repo.admin_get_user, target)
            if not item:
                return "User not found."
            return (
                f"User: {item['display_name'] or 'User'}\\n"
                f"WhatsApp ID: {item['whatsapp_id']}\\n"
                f"Role: {item['role']}\\n"
                f"Status: {'SUSPENDED' if item['is_suspended'] else 'active'}\\n"
                f"Joined: {item['created_at']}"
            )
        if command in {"/admin-suspend", "/admin-unsuspend"}:
            target = argument.strip()
            if not target:
                return f"Usage: {command} WHATSAPP_ID"
            try:
                changed = await asyncio.to_thread(
                    repo.admin_set_suspended, sender_id, target,
                    command == "/admin-suspend",
                )
            except ValueError as exc:
                return str(exc)
            if not changed:
                return "User not found."
            return ("User suspended: " if command == "/admin-suspend" else "User access restored: ") + target
        if command == "/admin-audit":
            await asyncio.to_thread(repo.admin_audit, sender_id, "view_audit_log")
            rows = await asyncio.to_thread(repo.admin_list_audit, 10)
            if not rows:
                return "No admin audit events yet."
            return "Recent admin activity:\\n" + "\\n".join(
                f"• {action} — target: {target or '-'} — by: {actor} — {created}"
                for actor, action, target, created in rows
            )
        return "Unknown admin command. Send /admin-help."
    if command in {"/help", "/menu", "/start"}:
        return HELP
    if command in {"/ping", "/status"}:
        return "W-BOT is online. WhatsApp gateway is connected to the backend."
    if command == "/clear":
        await asyncio.to_thread(repo.clear_user_history, chat_id, sender_id)
        return "Your messages in this chat were cleared from the bot's conversation history."
    if command == "/note":
        title, separator, body = argument.partition("|")
        if not separator or not title.strip() or not body.strip():
            return "Usage: /note title | note details"
        if message_id:
            await asyncio.to_thread(repo.create_note, sender_id, title.strip(), body.strip(), message_id)
        else:
            await asyncio.to_thread(repo.create_note, sender_id, title.strip(), body.strip())
        return "Note saved."
    if command == "/notes":
        notes = await asyncio.to_thread(repo.list_notes, sender_id)
        if not notes:
            return "You have no saved notes yet. Use /note title | details"
        return "Your notes:\n" + "\n".join(f"• {title}: {body}" for title, body in notes)
    if command == "/resource":
        try:
            subject, title, url, resource_type = parse_study_resource(argument)
        except ValueError as exc:
            return str(exc)
        if message_id:
            await asyncio.to_thread(repo.create_study_resource, sender_id, subject, title, url, resource_type, "", message_id)
        else:
            await asyncio.to_thread(repo.create_study_resource, sender_id, subject, title, url, resource_type)
        return "Study resource shared successfully."
    if command == "/resources":
        if not argument.strip():
            return "Usage: /resources subject"
        resources = await asyncio.to_thread(repo.list_study_resources, argument.strip())
        if not resources:
            return f"No shared resources found for {argument.strip()} yet."
        lines = [
            f"• {title} [{kind}]\n  {url}" + (f"\n  Tags: {tags}" if tags else "")
            for title, url, kind, tags in resources
        ]
        return f"📚 Resources for {argument.strip()}:\n" + "\n".join(lines)
    if command == "/remind":
        try:
            due, body = parse_reminder(argument)
        except ValueError as exc:
            return str(exc)
        if message_id:
            await asyncio.to_thread(repo.create_reminder, sender_id, body, due, message_id)
        else:
            await asyncio.to_thread(repo.create_reminder, sender_id, body, due)
        return f"Reminder saved for {due.isoformat()}."
    if command == "/reminders":
        reminders = await asyncio.to_thread(repo.list_reminders, sender_id)
        if not reminders:
            return "You have no pending reminders."
        return "Your reminders:\n" + "\n".join(f"• {body} — {due}" for body, due in reminders)
    if command == "/quiz":
        question = await asyncio.to_thread(repo.start_quiz, sender_id)
        if question is None:
            return "🎉 You've completed all available quiz questions. Use /leaderboard to see the scores."
        return _format_question(question)
    if command == "/answer":
        try:
            result = await asyncio.to_thread(repo.answer_quiz, sender_id, argument)
        except ValueError:
            return "Choose one option: /answer A, /answer B, /answer C or /answer D."
        if result is None:
            return "You don't have an active question. Send /quiz to start or resume."
        feedback = (
            "✅ Correct!" if result["correct"]
            else f"❌ Not quite. Correct answer: {result['correct_option']}."
        )
        response = (
            f"{feedback}\n{result['explanation']}\n"
            f"Score: {result['score']}/{result['total']}\n\n"
        )
        next_question = await asyncio.to_thread(repo.start_quiz, sender_id)
        if next_question is None:
            return response + "🏁 Quiz completed! Send /leaderboard to see the top scores."
        return response + _format_question(next_question)
    if command == "/cricket-alert":
        if not argument.strip():
            return "Usage: /cricket-alert team name"
        try:
            created = await asyncio.to_thread(repo.subscribe_cricket_alert, sender_id, argument.strip())
        except ValueError as exc:
            return str(exc)
        return ("Cricket team subscription saved: " if created else "Cricket team subscription re-enabled: ") + argument.strip() + ". Note: automatic match notifications are not enabled yet."
    if command == "/cricket-alerts":
        teams = await asyncio.to_thread(repo.list_cricket_alerts, sender_id)
        return "Your cricket subscriptions:\\n" + "\\n".join(f"• {team}" for team in teams) if teams else "You have no cricket subscriptions."
    if command == "/cricket-unalert":
        if not argument.strip():
            return "Usage: /cricket-unalert team name"
        removed = await asyncio.to_thread(repo.unsubscribe_cricket_alert, sender_id, argument.strip())
        return "Subscription disabled for " + argument.strip() + "." if removed else "No active subscription found for that team."
    if command == "/leaderboard":
        rows = await asyncio.to_thread(repo.quiz_leaderboard, 10)
        if not rows:
            return "No quiz scores yet. Send /quiz to begin."
        lines = [
            f"{index}. {name or 'Learner'} — {score} correct / {answered} answered"
            for index, (name, score, answered) in enumerate(rows, start=1)
        ]
        return "🏆 QUIZ LEADERBOARD\n" + "\n".join(lines)
    if command == "/joke":
        return random.choice(JOKES)
    if command in {"/study", "/explain"}:
        return None if argument.strip() else f"Usage: {command} your question or topic"
    utility_reply = await handle_utility_command(text)
    if utility_reply is not None:
        return utility_reply
    return "Unknown command. Send /help to see available commands."


def system_prompt(is_study: bool = False) -> str:
    base = (
        "You are W-BOT, a helpful WhatsApp assistant. Be respectful, concise, "
        "age-appropriate, and honest. Do not claim to perform actions unless "
        "the application confirms them. Keep each user's conversation context "
        "within that user's chat. Avoid unsafe instructions."
    )
    if is_study:
        base += " Explain study topics step by step in beginner-friendly language with examples."
    return base
