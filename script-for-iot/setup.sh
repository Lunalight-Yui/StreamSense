#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 tidak ditemukan. Install Python 3.11+ dulu." >&2
  exit 1
fi

if [ ! -d .venv ]; then
  echo "[setup] Membuat virtual environment .venv"
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip wheel >/dev/null
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt

if [ "${WITH_ML:-0}" = "1" ]; then
  python -m pip install -r requirements-ml.txt
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "[setup] .env dibuat dari .env.example. Isi webhook/password OBS bila perlu."
fi

mkdir -p data logs
echo "[setup] Selesai. Jalankan: ./run.sh"
