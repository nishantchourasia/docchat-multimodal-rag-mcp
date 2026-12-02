#!/usr/bin/env bash
# Starts FastAPI (which spawns the MCP server over stdio). Run from repo root.
set -e
cd "$(dirname "$0")/backend"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; }
[ -f .env ] || { cp .env.example .env; echo ">> Edit backend/.env and set OPENAI_API_KEY"; exit 1; }
exec .venv/bin/uvicorn app.api.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app
