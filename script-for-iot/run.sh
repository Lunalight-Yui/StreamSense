#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "Virtual environment belum ada. Jalankan ./setup.sh dulu." >&2
  exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate
mkdir -p data logs
exec python -m uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"
