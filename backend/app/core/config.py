from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "W-BOT"
    environment: str = "development"
    log_level: str = "INFO"

    # Groq
    groq_api_key: str = ""
    groq_model: str = ""

    # Turso
    turso_database_url: str = ""
    turso_auth_token: str = ""

    # Internal service authentication
    service_token: str = ""

    # Comma-separated exact WhatsApp sender IDs authorized for admin commands
    admin_whatsapp_ids: str = ""

    @property
    def admin_ids(self) -> set[str]:
        return {item.strip() for item in self.admin_whatsapp_ids.split(",") if item.strip()}

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
