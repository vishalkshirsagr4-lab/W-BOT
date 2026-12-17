# W-BOT v2 rebuild

## Fixed technology decisions

- AI inference: Groq API. The model ID is configured through `GROQ_MODEL`; do not hard-code a model that may later be retired.
- Primary database: Turso (libSQL).
- WhatsApp transport: Baileys in a persistent Node.js process.
- API/business logic: Python FastAPI.
- Deployment target: a continuously running container or VPS. Render sleeping services are not a fit for the WhatsApp socket process.
- Existing `main` branch remains unchanged while this rebuild is developed on `rebuild/groq-turso-vps`.

## Service boundaries

1. WhatsApp gateway owns the Baileys socket, pairing lifecycle, reconnect strategy, and inbound/outbound WhatsApp events.
2. FastAPI owns authentication, user authorization, command routing, AI orchestration, reminders, and application APIs.
3. Turso stores users, settings, chats, messages, reminders, notes, and durable job state.
4. Groq is called only by the backend. The WhatsApp gateway never receives the Groq key.

## Security requirements

- Keep all API keys and service tokens in deployment environment secrets.
- Never expose QR/session endpoints publicly without authentication.
- Authenticate gateway-to-backend requests with a dedicated service token and rotate it if exposed.
- Authorize every user-owned resource against the authenticated WhatsApp identity; never trust a phone number supplied in an arbitrary request body.
- Keep Baileys auth state outside Git and use persistent storage with restrictive file permissions.
- Redact tokens, pairing codes, phone numbers, and message content from logs.
- Apply rate limits and request-size limits to public API routes.

## Delivery stages

1. Foundation: settings, Groq adapter, Turso adapter, health endpoint, and automated checks.
2. WhatsApp gateway: Baileys lifecycle, pairing, authenticated internal API, reconnect and graceful shutdown.
3. Data model: schema migrations and repositories for users, chats, messages, reminders, and notes.
4. Bot behavior: conversation memory, command router, study/productivity, media, TTS, games, and admin tools.
5. Reliability: durable reminder worker, retries, idempotency, observability, backup/restore, and tests.
6. Deployment: container setup for a persistent host, health checks, secret configuration, and operator runbook.

## Important compatibility note

Baileys is an unofficial WhatsApp Web client library. Its behavior and compatibility can change when WhatsApp changes its web protocol. Keep the gateway isolated so the transport can be replaced without rewriting the backend.
