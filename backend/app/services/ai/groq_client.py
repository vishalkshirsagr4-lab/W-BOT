from groq import AsyncGroq

from app.core.config import settings


class AIConfigurationError(RuntimeError):
    pass


class GroqAI:
    """Small Groq adapter. Keep provider-specific code behind this service."""

    def __init__(self) -> None:
        if not settings.groq_api_key:
            raise AIConfigurationError("GROQ_API_KEY is not configured.")
        if not settings.groq_model:
            raise AIConfigurationError("GROQ_MODEL is not configured.")
        self.client = AsyncGroq(api_key=settings.groq_api_key)

    async def reply(self, messages: list[dict[str, str]]) -> str:
        try:
            response = await self.client.chat.completions.create(
                model=settings.groq_model,
                messages=messages,
            )
            content = response.choices[0].message.content
            return content or ""
        finally:
            await self.client.close()
