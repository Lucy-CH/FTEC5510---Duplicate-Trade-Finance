#!/bin/sh
# Production entrypoint: wait for PostgreSQL, rotate the read-only role password,
# migrate, re-apply least-privilege grants, seed once, then start uvicorn.
set -eu

cd /app

echo "[entrypoint] 1/4 waiting for database and applying LLM_READONLY_PASSWORD (if set)"
python bootstrap.py pre-migrate

echo "[entrypoint] 2/4 alembic upgrade head"
alembic upgrade head

echo "[entrypoint] 3/4 grant_readonly_role() + seed_if_empty()"
python bootstrap.py post-migrate

echo "[entrypoint] 4/4 starting uvicorn (production, no --reload)"
exec uvicorn main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --proxy-headers \
  --forwarded-allow-ips='*' \
  --no-server-header
