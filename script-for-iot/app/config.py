"""Konfigurasi aplikasi StreamSense.

Semua nilai bisa dioverride lewat environment variable atau file .env.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "y"}


def _as_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _resolve_path(value: str, default: str) -> Path:
    raw = Path(value or default)
    return raw if raw.is_absolute() else (BASE_DIR / raw).resolve()


@dataclass(slots=True)
class Settings:
    base_dir: Path = BASE_DIR
    host: str = "0.0.0.0"
    port: int = 8800

    db_path: Path = field(default_factory=lambda: BASE_DIR / "data" / "streamsense.db")
    retention_days: int = 7
    max_history_points: int = 240

    mqtt_enabled: bool = True
    mqtt_broker: str = "broker.hivemq.com"
    mqtt_port: int = 1883
    mqtt_topic_prefix: str = "prefixunikmu/streamsense"
    mqtt_client_id: str = "streamsense-server"
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_tls: bool = False

    discord_enabled: bool = True
    discord_webhook_url: str = ""
    discord_alert_cooldown_sec: int = 300

    # ThingSpeak: grafik sensor + skor ML di channel milik kelompok.
    thingspeak_enabled: bool = False
    thingspeak_channel_id: int = 0
    thingspeak_write_key: str = ""
    thingspeak_read_key: str = ""
    thingspeak_interval_sec: int = 20

    obs_enabled: bool = False
    obs_host: str = "127.0.0.1"
    obs_port: int = 4455
    obs_password: str = ""
    # delay setelah Start Streaming/Recording sebelum deteksi aktif (detik)
    obs_start_delay_sec: int = 5

    # Vision check (kamera) - jalan saat OBS live/recording.
    vision_enabled: bool = True
    vision_model_path: str = ""
    vision_camera_index: int = 0

    # Webhook khusus error device (dipisah dari webhook alert biasa).
    error_webhook_url: str = ""
    error_cooldown_sec: int = 300

    break_interval_min: int = 60
    posture_hold_sec: int = 3
    session_end_grace_sec: int = 90

    ml_model_path: Path = field(
        default_factory=lambda: BASE_DIR / "ml" / "artifacts" / "fatigue_model.joblib"
    )

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(BASE_DIR / ".env", override=False)
        base = BASE_DIR
        return cls(
            base_dir=base,
            host=os.getenv("HOST", "0.0.0.0"),
            port=_as_int(os.getenv("PORT"), 8800),
            db_path=_resolve_path(os.getenv("DB_PATH", ""), "data/streamsense.db"),
            retention_days=_as_int(os.getenv("RETENTION_DAYS"), 7),
            max_history_points=_as_int(os.getenv("MAX_HISTORY_POINTS"), 240),
            mqtt_enabled=_as_bool(os.getenv("MQTT_ENABLED"), True),
            mqtt_broker=os.getenv("MQTT_BROKER", "broker.hivemq.com"),
            mqtt_port=_as_int(os.getenv("MQTT_PORT"), 1883),
            mqtt_topic_prefix=os.getenv("MQTT_TOPIC_PREFIX", "prefixunikmu/streamsense").rstrip("/"),
            mqtt_client_id=os.getenv("MQTT_CLIENT_ID", "streamsense-server"),
            mqtt_username=os.getenv("MQTT_USERNAME", ""),
            mqtt_password=os.getenv("MQTT_PASSWORD", ""),
            mqtt_tls=_as_bool(os.getenv("MQTT_TLS"), False),
            discord_enabled=_as_bool(os.getenv("DISCORD_ENABLED"), True),
            discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", "").strip(),
            discord_alert_cooldown_sec=_as_int(os.getenv("DISCORD_ALERT_COOLDOWN_SEC"), 300),
            thingspeak_enabled=_as_bool(os.getenv("THINGSPEAK_ENABLED"), False),
            thingspeak_channel_id=_as_int(os.getenv("THINGSPEAK_CHANNEL_ID"), 0),
            thingspeak_write_key=os.getenv("THINGSPEAK_WRITE_KEY", "").strip(),
            thingspeak_read_key=os.getenv("THINGSPEAK_READ_KEY", "").strip(),
            thingspeak_interval_sec=_as_int(os.getenv("THINGSPEAK_INTERVAL_SEC"), 20),
            obs_enabled=_as_bool(os.getenv("OBS_ENABLED"), False),
            obs_host=os.getenv("OBS_HOST", "127.0.0.1"),
            obs_port=_as_int(os.getenv("OBS_PORT"), 4455),
            obs_password=os.getenv("OBS_PASSWORD", ""),
            obs_start_delay_sec=_as_int(os.getenv("OBS_START_DELAY_SEC"), 5),
            vision_enabled=_as_bool(os.getenv("VISION_ENABLED"), True),
            vision_model_path=os.getenv("VISION_MODEL_PATH", ""),
            vision_camera_index=_as_int(os.getenv("VISION_CAMERA_INDEX"), 0),
            error_webhook_url=os.getenv("ERROR_WEBHOOK_URL", "").strip(),
            error_cooldown_sec=_as_int(os.getenv("ERROR_COOLDOWN_SEC"), 300),
            break_interval_min=_as_int(os.getenv("BREAK_INTERVAL_MIN"), 60),
            posture_hold_sec=_as_int(os.getenv("POSTURE_HOLD_SEC"), 3),
            session_end_grace_sec=_as_int(os.getenv("SESSION_END_GRACE_SEC"), 90),
            ml_model_path=_resolve_path(
                os.getenv("ML_MODEL_PATH", ""), "ml/artifacts/fatigue_model.joblib"
            ),
        )


settings = Settings.from_env()
