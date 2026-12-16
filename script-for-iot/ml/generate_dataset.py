"""Buat dataset sintetis untuk model risiko kelelahan.

Dataset ini bukan data medis. Tujuannya supaya pipeline ML bisa dilatih dan
didemokan sebelum data sesi asli terkumpul. Setelah aplikasi dipakai, data asli
bisa diekspor dari dashboard (CSV) dan dipakai untuk retraining.
"""
from __future__ import annotations

import csv
import math
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ARTIFACT_DIR = BASE_DIR / "artifacts"
OUTPUT = ARTIFACT_DIR / "fatigue_dataset.csv"

FEATURES = [
    "session_minutes",
    "avg_temp",
    "avg_humidity",
    "avg_air",
    "avg_noise",
    "posture_alerts",
    "breaks",
]


def make_row(rng: random.Random) -> dict[str, float]:
    session_minutes = round(rng.betavariate(1.4, 2.2) * 180, 1)
    avg_temp = round(rng.gauss(25.2, 2.8), 1)
    avg_humidity = round(min(85, max(28, rng.gauss(52, 9))), 1)
    avg_air = round(min(98, max(8, rng.gauss(38, 18))), 1)
    avg_noise = round(min(88, max(28, rng.gauss(44, 11))), 1)
    breaks = max(0, min(6, int(session_minutes / 35) + rng.randint(-1, 1)))
    posture_alerts = max(
        0,
        min(
            15,
            int(max(0, 72 - rng.gauss(66, 16)) / 6)
            + rng.randint(0, 3)
            + (1 if session_minutes > 90 else 0),
        ),
    )

    risk = (
        0.24 * session_minutes
        + 0.85 * max(0.0, avg_noise - 45.0)
        + 2.4 * max(0.0, avg_temp - 26.5)
        + 0.35 * max(0.0, avg_air - 40.0)
        + 1.6 * posture_alerts
        - 3.2 * breaks
    )
    # Logistik: sesi pendek dan kondisi bagus tetap berisiko rendah.
    probability = 1.0 / (1.0 + math.exp(-(risk - 26.0) / 8.5))
    fatigue = probability * 100.0 + rng.gauss(0, 3.5)
    fatigue = round(max(0.0, min(100.0, fatigue)), 1)

    return {
        "session_minutes": session_minutes,
        "avg_temp": avg_temp,
        "avg_humidity": avg_humidity,
        "avg_air": avg_air,
        "avg_noise": avg_noise,
        "posture_alerts": posture_alerts,
        "breaks": breaks,
        "fatigue_risk": fatigue,
    }


def main(rows: int = 5000, seed: int = 42) -> None:
    rng = random.Random(seed)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*FEATURES, "fatigue_risk"])
        writer.writeheader()
        for _ in range(rows):
            writer.writerow(make_row(rng))
    print(f"Dataset ditulis ke {OUTPUT} ({rows} baris)")


if __name__ == "__main__":
    main()
