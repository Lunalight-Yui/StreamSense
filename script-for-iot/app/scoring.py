"""Aturan penilaian studio: checklist, skor kesehatan, dan alert."""
from __future__ import annotations

import time
from typing import Any

# Ambang batas dibuat longgar agar sensor murah tetap masuk akal.
LUX_IDEAL_MIN = 300.0
LUX_IDEAL_MAX = 1000.0
LUX_WARN_MIN = 150.0
LUX_WARN_MAX = 1500.0
TARGET_LUX = 500.0

NOISE_IDEAL = 45.0
NOISE_WARN = 55.0

TEMP_IDEAL_MIN = 20.0
TEMP_IDEAL_MAX = 26.5
TEMP_WARN_MIN = 18.0
TEMP_WARN_MAX = 30.0

HUM_IDEAL_MIN = 40.0
HUM_IDEAL_MAX = 60.0
HUM_WARN_MIN = 30.0
HUM_WARN_MAX = 70.0

AIR_IDEAL = 40.0
AIR_WARN = 70.0

DIST_IDEAL_MIN = 50.0
DIST_IDEAL_MAX = 90.0
DIST_WARN_MIN = 40.0
DIST_WARN_MAX = 110.0

CHECK_WEIGHTS = {
    "presence": 15,
    "light": 20,
    "noise": 20,
    "temp": 15,
    "humidity": 10,
    "air": 15,
    "posture": 5,
}


def _band(
    value: float,
    ideal_min: float,
    ideal_max: float,
    warn_min: float,
    warn_max: float,
) -> str:
    if ideal_min <= value <= ideal_max:
        return "ok"
    if warn_min <= value <= warn_max:
        return "warn"
    return "bad"


def _factor(status: str) -> float:
    return {"ok": 1.0, "warn": 0.55, "bad": 0.0, "unknown": 0.45}.get(status, 0.0)


def evaluate(
    *,
    lux: float,
    noise_db: float,
    temp_c: float,
    humidity: float,
    air_quality: float,
    distance_cm: float,
    presence: bool,
    posture_alert_active: bool = False,
    sitting_sec: int = 0,
    break_interval_min: int = 60,
) -> dict[str, Any]:
    """Hitung checklist, skor, dan alert dari satu set bacaan sensor."""

    light_status = _band(lux, LUX_IDEAL_MIN, LUX_IDEAL_MAX, LUX_WARN_MIN, LUX_WARN_MAX)
    noise_status = "ok" if noise_db <= NOISE_IDEAL else ("warn" if noise_db <= NOISE_WARN else "bad")
    temp_status = _band(temp_c, TEMP_IDEAL_MIN, TEMP_IDEAL_MAX, TEMP_WARN_MIN, TEMP_WARN_MAX)
    hum_status = _band(humidity, HUM_IDEAL_MIN, HUM_IDEAL_MAX, HUM_WARN_MIN, HUM_WARN_MAX)
    air_status = "ok" if air_quality <= AIR_IDEAL else ("warn" if air_quality <= AIR_WARN else "bad")
    if presence:
        posture_status = _band(
            distance_cm, DIST_IDEAL_MIN, DIST_IDEAL_MAX, DIST_WARN_MIN, DIST_WARN_MAX
        )
    else:
        posture_status = "unknown"

    checklist = [
        {
            "key": "presence",
            "label": "Ada orang di depan kamera",
            "ok": presence,
            "status": "ok" if presence else "bad",
            "value": "Terdeteksi" if presence else "Tidak ada",
            "hint": "Duduk di area kamera agar sesi dan postur terpantau.",
        },
        {
            "key": "light",
            "label": "Pencahayaan wajah",
            "ok": light_status == "ok",
            "status": light_status,
            "value": f"{lux:.0f} lux",
            "hint": "Ideal 300-1000 lux. Posisikan key light menghadap wajah.",
        },
        {
            "key": "noise",
            "label": "Kebisingan ruangan",
            "ok": noise_status == "ok",
            "status": noise_status,
            "value": f"{noise_db:.0f} dB",
            "hint": "Ideal di bawah 45 dB. Tutup jendela atau pakai mic cardioid.",
        },
        {
            "key": "temp",
            "label": "Suhu ruangan",
            "ok": temp_status == "ok",
            "status": temp_status,
            "value": f"{temp_c:.1f} C",
            "hint": "Ideal 20-26.5 C. Nyalakan kipas atau AC bila panas.",
        },
        {
            "key": "humidity",
            "label": "Kelembapan",
            "ok": hum_status == "ok",
            "status": hum_status,
            "value": f"{humidity:.0f}%",
            "hint": "Ideal 40-60%. Ventilasi ruangan bila terlalu lembap.",
        },
        {
            "key": "air",
            "label": "Kualitas udara",
            "ok": air_status == "ok",
            "status": air_status,
            "value": f"{air_quality:.0f}/100",
            "hint": "Angka relatif MQ-135. Buka ventilasi bila udara pengap.",
        },
        {
            "key": "posture",
            "label": "Jarak ke layar",
            "ok": posture_status == "ok" and not posture_alert_active,
            "status": "bad" if posture_alert_active else posture_status,
            "value": f"{distance_cm:.0f} cm" if presence else "Tidak ada orang",
            "hint": "Ideal 50-90 cm. Jangan terlalu dekat ke layar.",
        },
    ]

    ready_points = 0.0
    for item in checklist:
        weight = CHECK_WEIGHTS.get(item["key"], 0)
        if item["key"] == "posture" and posture_alert_active:
            ready_points += 0
        else:
            ready_points += weight * _factor(item["status"])
    ready = int(round(ready_points))
    ready = max(0, min(100, ready))
    all_ok = all(item["status"] == "ok" for item in checklist)
    ready_to_live = bool(presence and all_ok and ready >= 85)

    # Skor kesehatan: penalti dari lingkungan dan kebiasaan duduk.
    penalty = 0.0
    if temp_c > TEMP_IDEAL_MAX:
        penalty += min(20.0, (temp_c - TEMP_IDEAL_MAX) * 4.0)
    elif temp_c < TEMP_IDEAL_MIN:
        penalty += min(10.0, (TEMP_IDEAL_MIN - temp_c) * 3.0)
    if humidity > HUM_IDEAL_MAX:
        penalty += min(12.0, (humidity - HUM_IDEAL_MAX) * 0.8)
    elif humidity < HUM_IDEAL_MIN:
        penalty += min(8.0, (HUM_IDEAL_MIN - humidity) * 0.6)
    if air_quality > AIR_IDEAL:
        penalty += min(20.0, (air_quality - AIR_IDEAL) * 0.45)
    if noise_db > NOISE_IDEAL:
        penalty += min(20.0, (noise_db - NOISE_IDEAL) * 0.8)
    if presence:
        if distance_cm < DIST_IDEAL_MIN:
            penalty += min(15.0, (DIST_IDEAL_MIN - distance_cm) * 0.8)
        elif distance_cm > DIST_IDEAL_MAX:
            penalty += min(8.0, (distance_cm - DIST_IDEAL_MAX) * 0.2)
    if sitting_sec > break_interval_min * 60:
        penalty += min(15.0, (sitting_sec - break_interval_min * 60) / 60.0 * 0.3)
    health = int(round(max(0.0, min(100.0, 100.0 - penalty))))

    now = time.time()
    alerts: list[dict[str, Any]] = []
    if presence and light_status != "ok":
        alerts.append(
            _alert(
                "light",
                "warning" if light_status == "warn" else "critical",
                f"Pencahayaan {lux:.0f} lux",
                "Nyalakan key light." if lux < LUX_IDEAL_MIN else "Turunkan intensitas lampu.",
                now,
            )
        )
    if noise_status != "ok":
        alerts.append(
            _alert(
                "noise",
                "warning" if noise_status == "warn" else "critical",
                f"Noise {noise_db:.0f} dB",
                "Tutup jendela atau pakai mic cardioid." if noise_db > NOISE_IDEAL else "",
                now,
            )
        )
    if temp_status != "ok":
        alerts.append(
            _alert(
                "temp",
                "warning" if temp_status == "warn" else "critical",
                f"Suhu {temp_c:.1f} C",
                "Nyalakan kipas atau AC." if temp_c > TEMP_IDEAL_MAX else "Hangatkan ruangan.",
                now,
            )
        )
    if hum_status != "ok":
        alerts.append(
            _alert(
                "humidity",
                "warning" if hum_status == "warn" else "critical",
                f"Kelembapan {humidity:.0f}%",
                "Buka ventilasi atau nyalakan dehumidifier.",
                now,
            )
        )
    if air_status != "ok":
        alerts.append(
            _alert(
                "air",
                "warning" if air_status == "warn" else "critical",
                f"Udara {air_quality:.0f}/100",
                "Buka jendela atau ventilasi ruangan.",
                now,
            )
        )
    if presence and posture_alert_active:
        alerts.append(
            _alert(
                "posture",
                "critical",
                f"Terlalu dekat layar ({distance_cm:.0f} cm)",
                "Jaga jarak 50-90 cm dari layar.",
                now,
            )
        )
    if sitting_sec > break_interval_min * 60:
        alerts.append(
            _alert(
                "break",
                "warning",
                f"Sudah duduk {sitting_sec // 60} menit",
                "Istirahat 5 menit, lihat objek jauh 20 detik.",
                now,
            )
        )
    if not presence:
        alerts.append(
            _alert(
                "presence",
                "info",
                "Belum ada orang terdeteksi",
                "Sesi otomatis dimulai saat PIR mendeteksi kehadiran.",
                now,
            )
        )

    return {
        "checklist": checklist,
        "scores": {"ready": ready, "health": health},
        "ready_to_live": ready_to_live,
        "alerts": alerts,
        "status": {
            "light": light_status,
            "noise": noise_status,
            "temp": temp_status,
            "humidity": hum_status,
            "air": air_status,
            "posture": posture_status,
        },
    }


def _alert(key: str, severity: str, message: str, hint: str, ts: float) -> dict[str, Any]:
    return {
        "id": key,
        "severity": severity,
        "message": message,
        "hint": hint,
        "ts": ts,
    }


def heuristic_fatigue(
    *,
    session_minutes: float,
    avg_noise: float,
    avg_temp: float,
    avg_air: float,
    posture_alerts: int,
    breaks: int,
) -> int:
    """Perkiraan risiko kelelahan 0-100 tanpa model ML."""
    risk = 0.0
    risk += min(35.0, session_minutes * 0.22)
    risk += min(18.0, max(0.0, avg_noise - NOISE_IDEAL) * 0.7)
    risk += min(12.0, max(0.0, avg_temp - TEMP_IDEAL_MAX) * 2.0)
    risk += min(12.0, max(0.0, avg_air - AIR_IDEAL) * 0.3)
    risk += min(20.0, posture_alerts * 1.4)
    risk -= min(15.0, breaks * 3.0)
    return int(round(max(0.0, min(100.0, risk))))
