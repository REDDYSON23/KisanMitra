#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
npm ci
if [[ ! -f .env ]]; then
  cp .env.example .env
fi
