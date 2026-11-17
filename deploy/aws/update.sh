#!/usr/bin/env bash
# Pull the newest code from GitHub and restart PyTutor AI. Students' data in ~/pytutor-data is kept.
#   cd ~/pytutor-ai && bash deploy/aws/update.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
git pull --ff-only
sudo docker build -t pytutor .
sudo docker rm -f pytutor >/dev/null 2>&1 || true
sudo docker run -d --name pytutor --restart unless-stopped \
  -p 127.0.0.1:7860:7860 --env-file .env.prod -v "$HOME/pytutor-data:/data" pytutor >/dev/null
for _ in $(seq 1 60); do curl -fs http://127.0.0.1:7860/health >/dev/null 2>&1 && break; sleep 2; done
if curl -fs http://127.0.0.1:7860/health >/dev/null; then
  echo "Updated and running."
else
  echo "Not answering yet:"; sudo docker logs pytutor --tail 30; exit 1
fi
sudo docker image prune -f >/dev/null
