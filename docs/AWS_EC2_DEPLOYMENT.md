# Deploy W-BOT on AWS EC2 (Ubuntu)

This deployment runs the FastAPI backend and Baileys WhatsApp gateway as two Docker Compose services. Turso and Groq remain external services. WhatsApp authentication is stored in a named Docker volume.

## 1. EC2 and network

Use Ubuntu Server 24.04 LTS. For a personal bot, start with at least 2 vCPU and 2–4 GB RAM if available. Review EC2 and EBS charges in AWS.

Security group inbound rules:
- SSH TCP 22: your current public IP only.
- Do not expose ports 8000 or 3001 publicly. Compose binds the API to localhost and does not publish the WhatsApp gateway port.

Connect:
```bash
ssh -i your-key.pem ubuntu@YOUR_EC2_PUBLIC_IP
```

## 2. Install Docker Engine + Compose

Use Docker's official Ubuntu instructions: https://docs.docker.com/engine/install/ubuntu/

Then verify:
```bash
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

## 3. Clone main

```bash
git clone https://github.com/vishalkshirsagr4-lab/W-BOT.git
cd W-BOT
cp .env.example .env
nano .env
```

## 4. Configure root .env

| Variable | Value |
|---|---|
| ENVIRONMENT | production |
| LOG_LEVEL | INFO |
| GROQ_API_KEY | API key from https://console.groq.com/keys |
| GROQ_MODEL | Enabled model ID shown in your Groq account |
| TURSO_DATABASE_URL | Your Turso database URL (libsql://...) |
| TURSO_AUTH_TOKEN | Auth token for that database |
| SERVICE_TOKEN | Random secret generated on EC2 |
| ADMIN_WHATSAPP_IDS | Optional comma-separated exact gateway sender_id values; blank disables admin commands |
| WHATSAPP_PORT | 3001 |
| BACKEND_URL | http://api:8000 |
| BAILEYS_AUTH_DIR | /data/baileys |

Generate SERVICE_TOKEN:
```bash
openssl rand -hex 32
```

Use the same token in the single root .env loaded by both services. Never commit .env or paste real credentials into chat.

## 5. Apply database migrations

Apply all unapplied SQL files in backend/migrations in numeric filename order to the selected Turso database. Existing databases should receive only migrations not already applied. Do not drop/recreate the database.

## 6. Build and start

```bash
sudo docker compose config
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs -f whatsapp
```

On first startup, scan the QR printed in the WhatsApp gateway logs using the WhatsApp account you control. Ctrl+C exits log viewing only; containers continue running.

Backend health:
```bash
curl http://127.0.0.1:8000/health
sudo docker compose logs --tail=100 api
sudo docker compose logs --tail=100 whatsapp
```

Gateway health from inside its container:
```bash
sudo docker compose exec whatsapp node -e "fetch('http://127.0.0.1:3001/health').then(async r => { console.log(await r.text()); process.exit(r.ok ? 0 : 1) }).catch(e => { console.error(e); process.exit(1) })"
```

## 7. Updates and persistence

```bash
git pull --ff-only
sudo docker compose up -d --build
```

Compose uses restart: unless-stopped. Docker starts on boot and restarts stopped containers.

Stop without deleting the WhatsApp session:
```bash
sudo docker compose down
```

Never run docker compose down -v during routine updates; it deletes the persistent Baileys volume and forces re-pairing. Back up session data securely.

## Troubleshooting

- Check logs: sudo docker compose logs --tail=200 api whatsapp
- Groq errors: verify GROQ_API_KEY and GROQ_MODEL.
- Database errors: verify the Turso URL/token pair and migration status.
- Backend rejects gateway messages: verify SERVICE_TOKEN and both service health states.
- QR repeats after rebuild: check that the baileys_auth volume still exists.
- No QR: inspect gateway logs and confirm outbound internet access.

## Limitations

The rebuild README documents features that are not yet migrated. AWS deployment does not implement those missing features. Baileys is an unofficial WhatsApp Web client library and may break when WhatsApp changes its protocol. Use only with an account you control and follow WhatsApp's terms.
