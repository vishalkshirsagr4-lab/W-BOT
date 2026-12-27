# W-BOT

AI-powered WhatsApp assistant built with a persistent Baileys gateway, FastAPI, Groq, and Turso.

## Architecture

- **WhatsApp gateway:** Node.js + Baileys. Runs as a persistent service and stores pairing state in a durable volume.
- **Backend:** Python + FastAPI. Authenticates the gateway, routes commands, and manages AI conversations.
- **AI:** Groq API. Configure the model with `GROQ_MODEL`.
- **Database:** Turso (libSQL). Stores users, chats, messages, notes, reminders, and shared study resources.

## Local setup

1. Copy `.env.example` to `.env`.
2. Set `GROQ_API_KEY`, `GROQ_MODEL`, `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, and a long random `SERVICE_TOKEN`. Set `ADMIN_WHATSAPP_IDS` to a comma-separated allowlist of exact WhatsApp `sender_id` values for trusted administrators; leave it empty to disable admin commands.
3. Apply every SQL migration in `backend/migrations/` to Turso in numeric order. Existing installations must apply new migrations too; do not recreate the database. The quiz session and leaderboard feature requires migration `0003_quiz_sessions.sql`; cricket team subscriptions require `0004_cricket_alert_subscriptions.sql`; admin moderation requires `0005_admin_moderation.sql`; recoverable message processing and reminder retry support require `0006_reliable_processing.sql`.
4. Run `docker compose up --build`.
5. Scan the pairing QR shown in the WhatsApp gateway logs.
6. Keep the `baileys_auth` volume persistent. Do not delete it unless you intend to pair again.

## WhatsApp commands

### Chat and productivity
- `/help`, `/ping`, `/clear`
- `/note title | details`, `/notes`
- `/remind YYYY-MM-DDTHH:MM+05:30 reminder text`, `/reminders`
- `/study question`, `/explain topic`
- `/quiz` — start or resume a saved quiz session.
- `/answer B` — submit an answer; feedback and score are saved.
- `/leaderboard` — view the top quiz scores.
- `/cricket-alert India` — save a team subscription.
- `/cricket-alerts` — list your saved team subscriptions.
- `/cricket-unalert India` — disable a subscription.

### Admin and moderation (allowlist only)
- `/admin-help` — show restricted commands.
- `/admin-users` — list recent registered users.
- `/admin-user WHATSAPP_ID` — inspect a user.
- `/admin-suspend WHATSAPP_ID` / `/admin-unsuspend WHATSAPP_ID` — suspend or restore bot access.
- `/admin-audit` — inspect recent admin actions.

Only exact IDs in `ADMIN_WHATSAPP_IDS` are authorized. Admin actions are recorded in `admin_audit_log`; administrators cannot suspend their own account. Suspended users are blocked from bot commands and AI replies. Configure the allowlist securely and never commit real IDs or secrets.
- `/resource subject | title | https://link | pdf` — share a resource link.
- `/resources subject` — find shared resources for a subject.

Resource links must use HTTPS. Supported types: `note`, `pdf`, `pyq`, `video`, and `link`. The bot stores the link and metadata, not a copy of the uploaded file. Share only resources you have permission to distribute.

### Utilities and learning
- `/calc (12 + 8) * 3` — arithmetic-only calculator (does not execute Python).
- `/convert 10 km mi` — supports C/F, km/mi, kg/lbs, and m/ft.
- `/weather city` — requires optional `WEATHER_API_KEY`.
- `/cricket`, `/live`, `/score India` — requires optional `CRICKET_API_KEY`.
- `/quiz`, then `/answer B` — short practice quiz.
- `/time`, `/date`, `/joke`, `/quote`, `/motivate`.

Ordinary text messages are sent to Groq with recent chat history. Study and explain prompts use beginner-friendly step-by-step instructions.

Due reminders are polled by the connected WhatsApp gateway every 30 seconds. Keep the gateway process and its persistent storage running for delivery.

### Reliability and retry behavior
- Inbound WhatsApp message IDs are claimed in Turso with a lease. Concurrent duplicates do not run the command/AI flow twice; completed messages reuse their stored response on retry.
- `/note`, `/remind`, and `/resource` writes use the inbound message ID as an idempotency key, preventing duplicate records if processing is retried after a crash.
- Reminder delivery attempts are recorded. Failed sends are returned to the pending queue and retried up to five attempts. A reminder stuck in processing is reclaimed after its five-minute lease expires; exhausted reminders are marked failed with the last error.
- Reminder delivery is **at-least-once**, not exactly-once: if WhatsApp accepts a message but the gateway loses the acknowledgement, a later retry can deliver a duplicate. Check the reminder status and logs when investigating a duplicate.

## Feature migration status

Quiz progress is stored per WhatsApp user in Turso. A user can resume an unanswered question after a restart; each question is scored once per user, and `/leaderboard` ranks total correct answers. The current seeded quiz bank is small and should be expanded before production use.\n\nThe rebuild includes the text-based commands above. The following original features are **not yet migrated** and should not be considered active: TTS/audio media delivery, video downloading, full quiz/game sessions and leaderboards, automatic cricket match alert delivery (subscription storage is implemented, but scheduled match polling and WhatsApp notifications are not yet active), and full production moderation workflows. Basic allowlisted admin user listing, inspection, suspension, restoration, and audit logging are implemented; admin allowlist configuration and migrations `0005_admin_moderation.sql` and `0006_reliable_processing.sql` are required before enabling the full updated feature set. Production still needs stronger rate limiting, privacy controls, and operational review.

## Important

Baileys is an unofficial WhatsApp Web client library and may break when WhatsApp changes its protocol. Use only with an account you control and follow WhatsApp's terms. Never expose pairing QR codes or session files publicly. Keep all secrets in environment variables; never commit `.env` or session files.

See [docs/REBUILD_ARCHITECTURE.md](docs/REBUILD_ARCHITECTURE.md) for service boundaries and remaining work. For Ubuntu EC2 deployment, follow [docs/AWS_EC2_DEPLOYMENT.md](docs/AWS_EC2_DEPLOYMENT.md).
