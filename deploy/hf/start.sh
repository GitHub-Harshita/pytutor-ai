#!/bin/sh
# Database: Postgres if DATABASE_URL is set (e.g. a free Neon / Supabase database with pgvector),
# otherwise SQLite: in /data when the Space has persistent storage, else in the container
# (progress then resets whenever the Space restarts or goes to sleep).
if [ -z "$DATABASE_URL" ]; then
  if [ -d /data ] && [ -w /data ]; then
    export DATABASE_URL="sqlite:////data/pytutor.db"
  else
    export DATABASE_URL="sqlite:///$PWD/pytutor.db"
  fi
fi
if [ -z "$JWT_SECRET" ]; then
  echo "WARNING: JWT_SECRET secret is not set; using a random one (everyone is signed out on restart)." >&2
  JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  export JWT_SECRET
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}" --proxy-headers --forwarded-allow-ips="*"
