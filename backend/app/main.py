from fastapi import FastAPI

from app.core.config import settings
from app.api.routes import router as internal_router

app = FastAPI(title=settings.app_name, version="2.0.0")
app.include_router(internal_router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {"name": settings.app_name, "status": "running"}
