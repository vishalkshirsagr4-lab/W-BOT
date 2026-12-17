import asyncio

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import require_gateway_token
from app.database.repository import repository
from app.schemas.messages import IncomingMessage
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
        is_new = await asyncio.to_thread(
            repository.save_inbound,
            payload.message_id,
            payload.chat_id,
            payload.sender_id,
            text,
        )
        if not is_new:
            return {"reply": ""}

        command_reply = await handle_command(
            text, payload.sender_id, payload.chat_id, repository
        )
        if command_reply is not None:
            answer = command_reply
        else:
            history = await asyncio.to_thread(repository.get_history, payload.chat_id, payload.sender_id)
            # The current inbound message is already persisted in history.
            messages = [{"role": "system", "content": system_prompt(text.lower().startswith("/study "))}]
            messages.extend(history[-13:])
            if text.lower().startswith("/study "):
                messages[-1] = {
                    "role": "user",
                    "content": "Explain this study question step by step: " + text[7:].strip(),
                }
            try:
                ai = GroqAI()
                answer = await ai.reply(messages)
            except AIConfigurationError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except Exception as exc:
                raise HTTPException(status_code=502, detail="AI provider unavailable") from exc

        if answer:
            await asyncio.to_thread(
                repository.save_outbound,
                payload.message_id,
                payload.chat_id,
                payload.sender_id,
                answer,
            )
        return {"reply": answer or ""}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Message processing or database operation failed") from exc
