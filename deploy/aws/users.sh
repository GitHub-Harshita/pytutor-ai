#!/usr/bin/env bash
# Who signed up and how they're learning. Runs on the server only; nothing is exposed on the website.
#
#   bash deploy/aws/users.sh                  # summary + every registered user
#   bash deploy/aws/users.sh riya@gmail.com   # one student in detail (lessons, quiz, practice, questions)
set -euo pipefail
sudo docker exec pytutor python -m app.admin_report "$@"
