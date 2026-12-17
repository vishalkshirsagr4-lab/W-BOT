import secrets

from fastapi import Header, HTTPException, status

from app.core.config import settings


async def require_gateway_token(
    x_service_token: str = Header(default="", alias="X-Service-Token"),
) -> None:
    expected = settings.service_token
    if not expected or not secrets.compare_digest(x_service_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized service",
        )
