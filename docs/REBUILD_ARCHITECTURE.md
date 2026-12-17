# W-BOT v2 rebuild

## Fixed technology decisions

- AI inference: Groq API. The model ID is configured through `GROQ_MODEL`.
- Primary database: Turso (libSQL).
- WhatsApp transport: Baileys in a persistent Node.js process.
- API/business logic: Python FastAPI.
- Deployment target: a continuously running container or VPS.
- Existing `main` branch remains unchanged while this rebuild is developed on `rebuild/groq-turso-vps`.

## Implemented in the v2 message path

- Authenticated gateway-to-backend requests using `X-Service-Token`.
- Groq chat completions with recent conversation history.
- Turso persistence for user identities, chats, inbound/outbound messages, notes, and reminders.
- Sender-scoped conversation history, including in group chats.
- Commands: help, ping, note creation/listing, reminder creation/listing, clear-history, study helper, and clean jokes.
- Reminder polling and delivery by the persistent WhatsApp gateway.
- Reconnect attempts with bounded backoff for non-logout disconnects.
- Python command/repository tests and Node gateway parsing tests.

## Not yet migrated from the legacy bot

The old `main` branch still has features that are not yet connected to the v2 WhatsApp message path: TTS/media sending, cricket data and alerts, video-download flow, quizzes and games, study-resource sharing, weather and other utilities, admin/moderation commands, and their legacy MongoDB-backed data flows. These must be migrated to Turso and covered by tests before calling the rebuild complete.

## Service boundaries

1. WhatsApp gateway owns the Baileys socket, pairing lifecycle, reconnect strategy, inbound/outbound events, and reminder delivery.
2. FastAPI owns gateway authentication, command routing, AI orchestration, and persistence operations.
3. Turso stores users, chats, messages, reminders, and notes.
4. Groq is called only by the backend. The WhatsApp gateway never receives the Groq key.

## Security and reliability requirements still to complete

- Keep all API keys and service tokens in deployment environment secrets.
- Keep Baileys auth state outside Git and use persistent storage with restrictive file permissions.
- Complete per-command authorization, especially admin/moderation commands.
- Add request rate limits and stronger abuse controls.
- Add durable retry/recovery for reminders left in `processing` after gateway interruption.
- Add robust idempotency for command side effects and AI retry after transient failures.
- Add encryption for sensitive user data where required.
- Add integration tests against a disposable Turso database and a test WhatsApp account.
- Verify deployment, pairing, reconnect, and reminder delivery on the selected persistent host.

## Validation

CI checks Python compilation, the v2 command/repository test suite, and Node gateway tests. Passing CI does not prove live Groq, Turso, or WhatsApp credentials and connectivity; those require deployment smoke tests.

## Compatibility note

Baileys is an unofficial WhatsApp Web client library. Its behavior can change when WhatsApp changes its web protocol. Keep the gateway isolated so transport can be replaced without rewriting backend logic.
