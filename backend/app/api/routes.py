from fastapi import APIRouter, Depends, HTTPException

from app.core.security import require_gateway_token
from app.schemas.messages import IncomingMessage
from app.services.ai.groq_client import GroqAI, AIConfigurationError

router = APIRouter(prefix="/internal", tags=["gateway"])


@router.post("/message", dependencies=[Depends(require_gateway_token)])
async def process_message(payload: IncomingMessage) -> dict[str, str]:
    try:
        ai = GroqAI()
        answer = await ai.reply([
            {
                "role": "system",
                "content": (
                    "You are a helpful, respectful WhatsApp assistant. "
                    "Be concise, clear, and age-appropriate. Never claim to "
                    "have performed actions you did not perform."
                ),
            },
            {"role": "user", "content": payload.text},
        ])
    except AIConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="AI provider unavailable") from exc

    return {"reply": answer}
