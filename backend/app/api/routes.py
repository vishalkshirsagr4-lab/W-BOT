import asyncio

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import require_gateway_token
from app.core.config import settings
from app.database.repository import repository
from app.schemas.messages import IncomingMessage, ReminderAck
from app.services.ai.groq_client import GroqAI, AIConfigurationError
from app.services.bot import handle_command, system_prompt

router = APIRouter(prefix="/internal", tags=["gateway"])


@router.post("/message", dependencies=[Depends(require_gateway_token)])
async def process_message(payload: IncomingMessage) -> dict[str, str]:
    text = payload.text.strip()
    if not text:
        return {"reply": ""}

    try:
        await asyncio.to_thread(
            repository.register_identity,
            payload.sender_id,
            payload.sender_name,
            payload.chat_id,
            payload.is_group,
        )
        admin_authorized = payload.sender_id in settings.admin_ids
        is_suspended = await asyncio.to_thread(
            repository.is_user_suspended, payload.sender_id
        )
        if is_suspended and not admin_authorized:
            return {"reply": "This account is currently suspended. Contact the bot administrator if you believe this is a mistake."}

        claim_state = await asyncio.to_thread(
            repository.claim_inbound_message,
            payload.message_id,
            payload.chat_id,
            payload.sender_id,
            text,
        )
        if claim_state == "completed":
            cached_reply = await asyncio.to_thread(
                repository.get_message_response, payload.message_id
            )
            return {"reply": cached_reply}
        if claim_state != "acquired":
            raise HTTPException(status_code=409, detail="Message is already being processed")

        command_reply = await handle_command(
            text, payload.sender_id, payload.chat_id, repository,
            admin_authorized, payload.message_id,
        )
        if command_reply is not None:
            answer = command_reply
        else:
            history = await asyncio.to_thread(repository.get_history, payload.chat_id, payload.sender_id)
            normalized = text.lower()
            is_study = normalized.startswith(("/study ", "/explain "))
            messages = [{"role": "system", "content": system_prompt(is_study)}]
            messages.extend(history[-13:])
            if normalized.startswith("/study "):
                messages[-1] = {
                    "role": "user",
                    "content": "Explain this study question step by step, define difficult words, and give one simple example: " + text[7:].strip(),
                }
            elif normalized.startswith("/explain "):
                messages[-1] = {
                    "role": "user",
                    "content": "Explain this topic in simple beginner-friendly language, step by step, with an example: " + text[9:].strip(),
                }
            try:
                ai = GroqAI()
                answer = await ai.reply(messages)
            except AIConfigurationError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except Exception as exc:
                raise HTTPException(status_code=502, detail="AI provider unavailable") from exc

        await asyncio.to_thread(
            repository.complete_inbound_message,
            payload.message_id,
            payload.chat_id,
            payload.sender_id,
            answer or "",
        )
        return {"reply": answer or ""}
    except HTTPException:
        if 'claim_state' in locals() and claim_state == "acquired":
            await asyncio.to_thread(repository.release_message_claim, payload.message_id)
        raise
    except Exception as exc:
        if 'claim_state' in locals() and claim_state == "acquired":
            await asyncio.to_thread(repository.release_message_claim, payload.message_id)
        raise HTTPException(status_code=503, detail="Message processing or database operation failed") from exc


@router.get("/reminders/due", dependencies=[Depends(require_gateway_token)])
async def get_due_reminders() -> dict[str, list[dict[str, str]]]:
    """Claim due reminders for the persistent WhatsApp gateway to deliver."""
    try:
        reminders = await asyncio.to_thread(repository.claim_due_reminders)
        return {"reminders": reminders}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Could not load due reminders") from exc


@router.post("/reminders/{reminder_id}/ack", dependencies=[Depends(require_gateway_token)])
async def acknowledge_reminder(reminder_id: str, payload: ReminderAck) -> dict[str, bool]:
    try:
        await asyncio.to_thread(repository.finish_reminder, reminder_id, payload.status, payload.error)
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Could not update reminder status") from exc
