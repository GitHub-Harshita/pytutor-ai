#!/usr/bin/env bash
# One-time setup of PyTutor AI on a fresh Ubuntu EC2 server.
#
#   git clone https://github.com/<you>/pytutor-ai.git && cd pytutor-ai
#   bash deploy/aws/setup-ec2.sh
#
# It installs Docker, asks for your Gemini key, builds the app, starts it, and puts it behind
# free HTTPS (Caddy + an sslip.io address made from the server's IP). Safe to run again.
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
DATA_DIR="$HOME/pytutor-data"
ENV_FILE="$APP_DIR/.env.prod"
say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

cd "$APP_DIR"
[ -f Dockerfile ] || { echo "Run this from the pytutor-ai folder (no Dockerfile found in $APP_DIR)."; exit 1; }

say "1/6  Installing Docker (skipped if already there)"
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "${USER:-$(id -un)}" || true

say "2/6  Adding 2 GB of swap so the build doesn't run out of memory"
if ! sudo swapon --show | grep -q /swapfile; then
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

say "3/6  Secrets"
if [ -f "$ENV_FILE" ]; then
  echo "Keeping the existing $ENV_FILE (delete it and run again to start over)."
else
  echo "Paste your Gemini API key and press Enter (it stays hidden):"
  read -rs GEMINI_KEY; echo
  echo "Your email for the Admin page (sign up on the site with this email to see it; Enter to skip):"
  read -r ADMIN_EMAIL
  echo "Optional: Gmail address to send 'Forgot password' codes from (press Enter to skip):"
  read -r SMTP_USER
  SMTP_PASSWORD=""
  if [ -n "$SMTP_USER" ]; then
    echo "Paste the 16-letter Gmail App password (hidden):"
    read -rs SMTP_PASSWORD; echo
  fi
  umask 077
  cat > "$ENV_FILE" <<ENV
APP_ENV=prod
GEMINI_API_KEY=${GEMINI_KEY}
GEMINI_MODEL=gemini-3.5-flash-lite
ADMIN_EMAILS=${ADMIN_EMAIL}
JWT_SECRET=$(openssl rand -base64 48 | tr -d '\n/+=')
SMTP_HOST=$([ -n "$SMTP_USER" ] && echo smtp.gmail.com)
SMTP_PORT=587
SMTP_USER=${SMTP_USER}
SMTP_PASSWORD=$(echo "$SMTP_PASSWORD" | tr -d ' ')
SMTP_FROM=$([ -n "$SMTP_USER" ] && echo "PyTutor AI <${SMTP_USER}>")
ENV
  echo "Saved to $ENV_FILE (only you can read it)."
fi

say "4/6  Building the app (5-10 minutes the first time)"
sudo docker build -t pytutor .

say "5/6  Starting the app"
mkdir -p "$DATA_DIR" && sudo chown 1000:1000 "$DATA_DIR"   # the app runs as user 1000 inside the container
sudo docker rm -f pytutor >/dev/null 2>&1 || true
sudo docker run -d --name pytutor --restart unless-stopped \
  -p 127.0.0.1:7860:7860 --env-file "$ENV_FILE" -v "$DATA_DIR:/data" pytutor >/dev/null

say "6/6  Free HTTPS"
TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 60" || true)
IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4 || true)
[ -n "$IP" ] || IP=$(curl -s https://checkip.amazonaws.com | tr -d '[:space:]')
DOMAIN="$(echo "$IP" | tr . -).sslip.io"
sudo docker rm -f caddy >/dev/null 2>&1 || true
sudo docker run -d --name caddy --restart unless-stopped --network host -v caddy-data:/data \
  caddy:2 caddy reverse-proxy --from "$DOMAIN" --to 127.0.0.1:7860 >/dev/null

echo "Waiting for the app to come up..."
for _ in $(seq 1 60); do
  curl -fs http://127.0.0.1:7860/health >/dev/null 2>&1 && break
  sleep 2
done
if curl -fs http://127.0.0.1:7860/health >/dev/null 2>&1; then
  printf '\n\033[1;32mPyTutor AI is live:  https://%s\033[0m\n' "$DOMAIN"
  echo "(The HTTPS certificate can take a minute on the very first visit.)"
  echo "Update later with:  bash deploy/aws/update.sh"
else
  echo "The app didn't answer yet. See what it says with:  sudo docker logs pytutor --tail 50"
  exit 1
fi
