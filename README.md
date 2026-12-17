# W-BOT

AI-powered WhatsApp assistant built with a persistent Baileys gateway, FastAPI, Groq, and Turso.

## Architecture

- **WhatsApp gateway:** Node.js + Baileys. Runs as a persistent service and stores pairing state in a durable volume.
- **Backend:** Python + FastAPI. Authenticates the gateway, routes commands, and manages AI conversations.
- **AI:** Groq API. Configure the model with `GROQ_MODEL`.
- **Database:** Turso (libSQL). Stores users, chats, messages, notes, and reminders.

## Local setup

1. Copy `.env.example` to `.env`.
2. Set `GROQ_API_KEY`, `GROQ_MODEL`, `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, and a long random `SERVICE_TOKEN`.
3. Apply `backend/migrations/0001_initial.sql` to the Turso database.
4. Run `docker compose up --build`.
5. Scan the pairing QR shown in the WhatsApp gateway logs.
6. Keep the `baileys_auth` volume persistent. Do not delete it unless you intend to pair again.

## WhatsApp commands currently wired to the v2 backend

- `/help`, `/ping`
- `/note title | details`, `/notes`
- `/remind YYYY-MM-DDTHH:MM+05:30 reminder text`, `/reminders`
- `/clear`, `/study question`, `/joke`
- Any ordinary text message is sent to Groq with recent chat history.

Due reminders are polled by the connected WhatsApp gateway every 30 seconds. Keep the gateway process and its persistent storage running for delivery.

## Migration status

This is an active rebuild, not yet feature-complete. The original `main` branch contains additional legacy features that still need migration and integration testing, including TTS/media replies, cricket updates, video-download handling, quiz/game flows, study-resource sharing, weather/utilities, and admin/moderation commands. Do not assume those legacy modules are active in the v2 WhatsApp message flow yet.

## Important

Baileys is an unofficial WhatsApp Web client library and may break when WhatsApp changes its protocol. Use only with an account you control and follow WhatsApp's terms. Never expose pairing QR codes or session files publicly. Keep all secrets in environment variables; never commit `.env` or session files.

See [docs/REBUILD_ARCHITECTURE.md](docs/REBUILD_ARCHITECTURE.md) for service boundaries and remaining work.
