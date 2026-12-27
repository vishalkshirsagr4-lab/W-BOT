# Deploy W-BOT on AWS EC2 (Ubuntu)

This deployment runs the FastAPI backend and Baileys WhatsApp gateway as two Docker Compose services. Turso and Groq remain external managed services. The WhatsApp authentication state is stored in a named Docker volume so a container rebuild does not require pairing again.

## 1. EC2 setup

Use an Ubuntu Server 24.04 LTS EC2 instance. For a small personal bot, start with at least 2 vCPU and 2–4 GB RAM if available; browser/protocol and Python dependencies can be memory-sensitive. Check your instance and EBS charges in AWS before launching.

In the EC2 security group, allow inbound **SSH (TCP 22) from My IP only**. This Compose file binds the API health port to EC2 loopback and does not publish the WhatsApp gateway port, so do not open ports 8000 or 3001 to the internet. Security groups are the instance-level inbound firewall.

Connect from your computer:

```bash
ssh -i your-key.pem ubuntu@YOUR_EC2_PUBLIC_IP
```

## 2. Install Docker Engine and Compose

Run on Ubuntu EC2:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

Use `sudo docker` commands initially. Adding a user to the docker group grants root-equivalent privileges, so do not do that casually.

## 3. Get the deployment branch

```bash
git clone --branch aws/production-deploy https://github.com/vishalkshirsagr4-lab/W-BOT.git
cd W-BOT
cp .env.example .env
nano .env
```

## 4. Fill in .env

Set these values in the root `.env` file on EC2:

| Variable | What to enter |
|---|---|
| `ENVIRONMENT` | `production` |
| `LOG_LEVEL` | `INFO` |
| `GROQ_API_KEY` | API key created in your Groq account |
| `GROQ_MODEL` | An enabled model ID shown in your Groq account |
| `TURSO_DATABASE_URL` | Your Turso database URL, including its `libsql://` scheme |
| `TURSO_AUTH_TOKEN` | Auth token for that same Turso database |
| `SERVICE_TOKEN` | A long random secret shared by both containers |
| `ADMIN_WHATSAPP_IDS` | Optional comma-separated exact gateway `sender_id` values; blank disables admin commands |
| `WHATSAPP_PORT` | Keep `3001` |
| `BACKEND_URL` | Keep `http://api:8000` for Docker Compose |
| `BAILEYS_AUTH_DIR` | Keep `/data/baileys` for the persistent container volume |

Generate the internal token on EC2 with:

```bash
openssl rand -hex 32
```

Paste the output as `SERVICE_TOKEN`. Do not paste real keys or tokens into chat, GitHub, screenshots, or the README. Keep the same `SERVICE_TOKEN` for both services because Compose loads the same root `.env` into each.

## 5. Apply Turso migrations

Before first start, apply **all** SQL files in `backend/migrations/` to the selected Turso database, in numeric filename order. For an existing database, apply only migrations that have not already been applied. Do not drop or recreate a database to apply updates. Use the Turso SQL shell/dashboard you normally use, and verify each migration succeeds before starting the bot.

## 6. Build and start

```bash
sudo docker compose config
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=150 whatsapp
```

On first start, the WhatsApp gateway prints a pairing QR in the logs. Scan it from WhatsApp on the account you control. Keep the logs command running while scanning; press Ctrl+C to stop viewing logs (the containers keep running).

Check the backend health endpoint from the EC2 host:

```bash
curl http://127.0.0.1:8000/health
sudo docker compose logs --tail=100 api
sudo docker compose logs --tail=100 whatsapp
```

The gateway health endpoint is internal to its container. Check its state in the gateway logs and with:

```bash
sudo docker compose exec whatsapp node -e "fetch('http://127.0.0.1:3001/health').then(async r => { console.log(await r.text()); process.exit(r.ok ? 0 : 1) }).catch(e => { console.error(e); process.exit(1) })"
```

## 7. Keep it running and update it

Compose uses `restart: unless-stopped`; Docker starts on boot and restarts exited containers. To inspect:

```bash
sudo docker compose ps
sudo docker compose logs -f
```

To update after a new commit is pushed to this branch:

```bash
git pull --ff-only
sudo docker compose up -d --build
sudo docker image prune -f
```

To stop services without deleting the WhatsApp login:

```bash
sudo docker compose down
```

**Never run `docker compose down -v`** unless you intentionally want to delete the `baileys_auth` volume and pair WhatsApp again. Back up the volume securely; it contains account session credentials.

## Troubleshooting

- **Container exits immediately:** inspect `sudo docker compose logs --tail=200 api whatsapp`; check required environment variables and image build errors.
- **Backend reports AI configuration missing:** check `GROQ_API_KEY` and `GROQ_MODEL` in the root `.env`.
- **Database errors:** verify the Turso URL/token pair and confirm all migrations were applied to that database.
- **Gateway says backend rejected message:** confirm both containers are healthy and `SERVICE_TOKEN` is identical in the root `.env`.
- **QR appears again after rebuild:** confirm the named `baileys_auth` volume still exists; do not use `down -v`.
- **No QR appears:** check the gateway logs for Baileys startup/version-fetch errors and confirm the EC2 instance has outbound internet access.

## Important limitations

This deployment guide makes the current rebuild branch easier to run; it does not mean every legacy feature has been migrated. Check the main README's feature-migration status before relying on features marked incomplete. Baileys is an unofficial WhatsApp Web client library and can stop working after upstream protocol changes. Use only with an account you control and follow WhatsApp's terms.
