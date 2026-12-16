"""Smoke test manual terhadap server StreamSense yang sedang berjalan.

Contoh:
    .venv/bin/python scripts/smoke.py
    .venv/bin/python scripts/smoke.py --discord
"""
from __future__ import annotations

import argparse
import sys
import time
from typing import Any

import requests


def show(label: str, value: Any) -> None:
    print(f"[ok] {label}: {value}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test server StreamSense")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--discord", action="store_true", help="Kirim pesan tes Discord")
    args = parser.parse_args()

    base = args.url.rstrip("/")
    session = requests.Session()

    def get(path: str) -> requests.Response:
        response = session.get(f"{base}{path}", timeout=10)
        response.raise_for_status()
        return response

    def post(path: str, payload: dict[str, Any] | None = None) -> requests.Response:
        response = session.post(f"{base}{path}", json=payload or {}, timeout=15)
        response.raise_for_status()
        return response

    health = get("/api/health").json()
    show("health", f"ok={health['ok']} mqtt={health['mqtt_connected']} ml={health['fatigue_model']}")

    reading = {
        "device_id": "smoke-test",
        "lux": 520,
        "noise_db": 38,
        "temp_c": 24,
        "humidity": 50,
        "air_quality": 26,
        "distance_cm": 65,
        "presence": True,
        "simulated": True,
    }
    ingest = post("/api/ingest", reading).json()
    show("ingest", f"ready={ingest['scores']['ready']} health={ingest['scores']['health']}")

    state = get("/api/state").json()
    assert state["session"]["active"], "sesi seharusnya aktif setelah presence"
    show("session", f"active={state['session']['active']} device={state['device_id']}")

    noisy = {**reading, "noise_db": 70, "distance_cm": 32}
    noisy_state = post("/api/ingest", noisy).json()
    noise_alert = any(alert["id"] == "noise" for alert in noisy_state["alerts"])
    show("alert noise", noise_alert)
    assert noise_alert, "alert noise tidak muncul"

    scenario = post("/api/demo/scenario", {"scenario": "dark", "duration_sec": 10}).json()
    show("scenario", scenario["scenario"])
    auto = post("/api/demo/scenario", {"scenario": "auto"}).json()
    show("scenario reset", auto["scenario"])

    broken = post("/api/session/break").json()
    show("break", f"breaks={broken['session']['breaks']}")

    csv_response = get("/api/export.csv?minutes=60")
    csv_lines = csv_response.text.strip().splitlines()
    show("csv export", f"{len(csv_lines)} baris, {csv_response.headers['content-type']}")
    assert csv_lines[0].startswith("timestamp,epoch,device_id"), "header CSV tidak sesuai"

    on_air = post("/api/onair", {"active": True, "source": "manual"}).json()
    show("on air", f"active={on_air['on_air']} source={on_air['on_air_source']}")
    off_air = post("/api/onair", {"active": False}).json()
    show("off air", f"active={off_air['on_air']}")

    stopped = post("/api/session/stop", {"reason": "smoke-test"}).json()
    summary = stopped["summary"]
    show(
        "session summary",
        f"duration={summary['duration_sec']}s ready={summary['ready_score']} health={summary['health_score']}",
    )
    assert summary["reason"] == "smoke-test"

    if args.discord:
        discord = post("/api/test/discord").json()
        show("discord test", discord.get("message") or discord)
        if not discord.get("ok"):
            return 1

    sessions = get("/api/sessions?limit=5").json()["sessions"]
    show("sessions", f"{len(sessions)} tersimpan")

    print("\nSemua smoke test lulus.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.RequestException as exc:
        print(f"[gagal] {exc}", file=sys.stderr)
        sys.exit(1)
