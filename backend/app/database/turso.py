"""Turso connection factory.

Uses Turso's HTTP-based Python driver. Create a short-lived connection per
operation unless a future load test justifies a managed pool.
"""
import turso_serverless

from app.core.config import settings


class DatabaseConfigurationError(RuntimeError):
    pass


def connect():
    if not settings.turso_database_url or not settings.turso_auth_token:
        raise DatabaseConfigurationError(
            "TURSO_DATABASE_URL and TURSO_AUTH_TOKEN must be configured."
        )
    return turso_serverless.connect(
        settings.turso_database_url,
        auth_token=settings.turso_auth_token,
    )
