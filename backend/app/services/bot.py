"""Command handling shared by the WhatsApp message endpoint."""
from __future__ import annotations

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
    "/calc expression — safe arithmetic calculator\n"
    "/convert 10 km mi — unit conversion\n"
    "/weather city — current weather (needs WEATHER_API_KEY)\n"
    "/cricket or /score India — live cricket (needs CRICKET_API_KEY)\n"
    "/quiz and /answer B — sample learning quiz\n"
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


async def handle_command(text: str, sender_id: str, chat_id: str, repo) -> Optional[str]:
    command, _, argument = text.strip().partition(" ")
    command = command.lower()

    if not command.startswith("/"):
        return None
    if command in {"/help", "/menu", "/start"}:
        return HELP
    if command in {"/ping", "/status"}:
        return "W-BOT is online. WhatsApp gateway is connected to the backend."
    if command == "/clear":
        await __import__("asyncio").to_thread(repo.clear_user_history, chat_id, sender_id)
        return "Your messages in this chat were cleared from the bot's conversation history."
    if command == "/note":
        title, separator, body = argument.partition("|")
        if not separator or not title.strip() or not body.strip():
            return "Usage: /note title | note details"
        await __import__("asyncio").to_thread(repo.create_note, sender_id, title.strip(), body.strip())
        return "Note saved."
    if command == "/notes":
        notes = await __import__("asyncio").to_thread(repo.list_notes, sender_id)
        if not notes:
            return "You have no saved notes yet. Use /note title | details"
        return "Your notes:\n" + "\n".join(f"• {title}: {body}" for title, body in notes)
    if command == "/resource":
        try:
            subject, title, url, resource_type = parse_study_resource(argument)
        except ValueError as exc:
            return str(exc)
        await __import__("asyncio").to_thread(
            repo.create_study_resource, sender_id, subject, title, url, resource_type
        )
        return "Study resource shared successfully."
    if command == "/resources":
        if not argument.strip():
            return "Usage: /resources subject"
        resources = await __import__("asyncio").to_thread(
            repo.list_study_resources, argument.strip()
        )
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
        await __import__("asyncio").to_thread(repo.create_reminder, sender_id, body, due)
        return f"Reminder saved for {due.isoformat()}."
    if command == "/reminders":
        reminders = await __import__("asyncio").to_thread(repo.list_reminders, sender_id)
        if not reminders:
            return "You have no pending reminders."
        return "Your reminders:\n" + "\n".join(f"• {body} — {due}" for body, due in reminders)
    if command == "/joke":
        import random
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
