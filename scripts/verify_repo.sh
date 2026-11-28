#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --project backend --locked
uv run --project backend ruff check backend scripts/validate_contracts.py scripts/probe_providers.py
uv run --project backend ruff format --check backend scripts/validate_contracts.py scripts/probe_providers.py
uv run --project backend mypy backend/src
uv run --project backend pytest backend/tests
npm --prefix apps/admin ci
npm --prefix apps/admin run build
docker compose -f infrastructure/compose.yaml config --quiet
