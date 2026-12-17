# W-BOT

AI-powered WhatsApp assistant built with a persistent Baileys gateway, FastAPI, Groq, and Turso.

## Architecture

- **WhatsApp gateway:** Node.js + Baileys. Must run as a persistent service with durable storage for its authentication state.
- **Backend:** Python + FastAPI. Owns command handling and AI orchestration.
- **AI:** Groq API. Configure the model with `GROQ_MODEL`.
- **Database:** Turso (libSQL). Credentials are provided through environment variables.

## Local setup

1. Copy `.env.example` to `.env`.
2. Fill in `GROQ_API_KEY`, `GROQ_MODEL`, `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, and a long random `SERVICE_TOKEN`.
3. Build and start with `docker compose up --build`.
4. Scan the Baileys pairing QR from the WhatsApp gateway logs.
5. Keep the `baileys_auth` volume persistent. Do not delete it unless you intend to pair again.

## Turso schema

Apply `backend/migrations/0001_initial.sql` to your Turso database using the Turso CLI or your preferred libSQL migration runner.

## Important

Baileys is an unofficial WhatsApp Web client library and may break when WhatsApp changes its protocol. Use only with an account you control and follow WhatsApp's terms. Never expose pairing QR codes or session files publicly.

See [docs/REBUILD_ARCHITECTURE.md](docs/REBUILD_ARCHITECTURE.md) for service boundaries and security requirements.
