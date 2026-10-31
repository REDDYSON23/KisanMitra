#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
nohup python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --env-file .env >/tmp/kisanmitra-api.log 2>&1 &
nohup npm run dev -- --host 0.0.0.0 >/tmp/kisanmitra-web.log 2>&1 &
echo "KisanMitra API and dashboard are starting. Open the forwarded 5173 port."
