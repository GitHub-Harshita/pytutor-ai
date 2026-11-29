#!/usr/bin/env bash
# Who signed up and how they're learning. Runs on the server only; nothing is exposed on the website.
#
#   bash deploy/aws/users.sh                  # summary + every registered user
#   bash deploy/aws/users.sh riya@gmail.com   # one student in detail (lessons, quiz, practice, questions)
set -euo pipefail

# The app picks its database when it starts (deploy/hf/start.sh); read that choice from the running
# app so the report opens the same database, not an empty one.
DB_URL=$(sudo docker exec pytutor cat /proc/1/environ | tr '\0' '\n' | grep -a '^DATABASE_URL=' | cut -d= -f2- || true)
DB_URL=${DB_URL:-sqlite:////data/pytutor.db}
sudo docker exec -e "DATABASE_URL=$DB_URL" pytutor python -m app.admin_report "$@"
