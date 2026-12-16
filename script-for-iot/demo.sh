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

PORT="${PORT:-8800}"
LOG="logs/server.log"

echo "[demo] Menjalankan server di http://127.0.0.1:${PORT}"
python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" >"$LOG" 2>&1 &
SERVER_PID=$!

cleanup() {
  if [ "${CLEANED:-0}" = "1" ]; then
    return
  fi
  CLEANED=1
  echo ""
  echo "[demo] Menghentikan simulator dan server..."
  kill "${SIM_PID:-}" 2>/dev/null || true
  kill "$SERVER_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done

if ! curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
  echo "[demo] Server gagal start. Cek logs/server.log" >&2
  exit 1
fi

echo "[demo] Server siap. Menjalankan simulator (HTTP mode)."
echo "[demo] Buka http://127.0.0.1:${PORT} di browser."
echo "[demo] Tekan Ctrl+C untuk berhenti."

python -m simulator --mode http --url "http://127.0.0.1:${PORT}" --interval 2 &
SIM_PID=$!
wait "$SIM_PID"
