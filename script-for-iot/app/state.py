"""State machine StreamSense: sesi, skor, alert, aktuator, dan command MQTT."""
from __future__ import annotations

import copy
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .config import Settings
from .db import Database
from .fatigue import FatigueModel
from .models import SensorReading
from .scoring import (
    DIST_WARN_MIN,
    NOISE_WARN,
    TARGET_LUX,
    evaluate,
)

log = logging.getLogger(__name__)

BREAK_REPEAT_SEC = 20 * 60
PRESENCE_GRACE_RESET_SEC = 30


@dataclass
class SessionTracker:
    active: bool = False
    started_at: float | None = None
    presence_since: float | None = None
    absent_since: float | None = None
    sitting_started_at: float | None = None
    breaks: int = 0
    posture_alerts: int = 0
    noise_alerts: int = 0
    last_break_reminder: float = 0.0
    sample_count: int = 0
    sum_temp: float = 0.0
    sum_humidity: float = 0.0
    sum_lux: float = 0.0
    sum_noise: float = 0.0
    sum_air: float = 0.0
    max_noise: float = 0.0
    sum_ready: float = 0.0
    sum_health: float = 0.0

    def reset_aggregates(self) -> None:
        self.sample_count = 0
        self.sum_temp = 0.0
        self.sum_humidity = 0.0
        self.sum_lux = 0.0
        self.sum_noise = 0.0
        self.sum_air = 0.0
        self.max_noise = 0.0
        self.sum_ready = 0.0
        self.sum_health = 0.0

    def add_sample(
        self,
        *,
        lux: float,
        noise_db: float,
        temp_c: float,
        humidity: float,
        air_quality: float,
        ready: int,
        health: int,
    ) -> None:
        self.sample_count += 1
        self.sum_lux += lux
        self.sum_noise += noise_db
        self.sum_temp += temp_c
        self.sum_humidity += humidity
        self.sum_air += air_quality
        self.max_noise = max(self.max_noise, noise_db)
        self.sum_ready += ready
        self.sum_health += health

    def averages(self) -> dict[str, float]:
        n = max(1, self.sample_count)
        return {
            "avg_lux": self.sum_lux / n,
            "avg_noise": self.sum_noise / n,
            "avg_temp": self.sum_temp / n,
            "avg_humidity": self.sum_humidity / n,
            "avg_air": self.sum_air / n,
            "avg_ready": self.sum_ready / n,
            "avg_health": self.sum_health / n,
            "peak_noise": self.max_noise,
        }


class StreamStateManager:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        fatigue: FatigueModel,
        notifier: Any,
        publish_command: Callable[[dict[str, Any]], None] | None = None,
        publish_scenario: Callable[[str], None] | None = None,
        publish_state: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.settings = settings
        self.db = db
        self.fatigue = fatigue
        self.notifier = notifier
        self._publish_command = publish_command or (lambda _payload: None)
        self._publish_scenario = publish_scenario or (lambda _name: None)
        self._publish_state_cb = publish_state or (lambda _payload: None)

        self.session = SessionTracker()
        self.latest: dict[str, Any] | None = None
        self.latest_ts: float | None = None
        self.device_id: str | None = None
        self.ingest_source: str | None = None
        self.simulated = False
        self.on_air = False
        self.on_air_source = "none"
        self.mqtt_connected = False
        self.obs_connected = False

        self.scenario = "auto"
        self.scenario_until: float | None = None
        self._scenario_last_published = "auto"

        self._light_pwm = 0.0
        self._fan = False
        self._buzzer = False
        self._commands: dict[str, Any] = {
            "light_pwm": 0,
            "fan": False,
            "buzzer": False,
            "on_air_led": False,
            "on_air": False,
        }
        self._last_published: dict[str, Any] | None = None
        self._last_state_publish = 0.0

        self._last_presence = False
        self._last_noise: float | None = None
        self._posture_since: float | None = None
        self._posture_active = False
        self._active_alert_ids: set[str] = set()
        self._light_pending = False

        self._state: dict[str, Any] = self._empty_state(time.time())
        self.last_summary: dict[str, Any] | None = None

    # ------------------------------------------------------------------ core
    def ingest(self, payload: SensorReading, source: str = "http") -> dict[str, Any]:
        now = time.time()
        ts = now
        if payload.ts is not None and abs(payload.ts - now) <= 300:
            ts = float(payload.ts)

        presence = bool(payload.presence)
        was_present = self._last_presence
        if presence:
            if (
                not was_present
                and self.session.absent_since is not None
                and now - self.session.absent_since >= PRESENCE_GRACE_RESET_SEC
                and self.session.active
            ):
                self.session.breaks += 1
                self.session.sitting_started_at = now
                self.session.last_break_reminder = now
                self.db.insert_event(now, "break", "info", "Istirahat terdeteksi")
            if self.session.active and self.session.sitting_started_at is None:
                self.session.sitting_started_at = now
            if not self.session.active:
                self._start_session(now, "presence")
            self.session.absent_since = None
            if self.session.presence_since is None:
                self.session.presence_since = now
        else:
            if was_present:
                self.session.absent_since = now
            self.session.presence_since = None
            if self.on_air and not self.session.active:
                self._start_session(now, "on_air")

        # Postur: harus bertahan beberapa detik agar tidak false positive.
        if presence and payload.distance_cm < DIST_WARN_MIN:
            if self._posture_since is None:
                self._posture_since = now
            if (
                not self._posture_active
                and now - self._posture_since >= self.settings.posture_hold_sec
            ):
                self._posture_active = True
                self.session.posture_alerts += 1
                self.db.insert_event(
                    now,
                    "posture",
                    "warning",
                    f"Terlalu dekat layar ({payload.distance_cm:.0f} cm)",
                )
        else:
            self._posture_since = None
            self._posture_active = False

        if (
            payload.noise_db > NOISE_WARN
            and (self._last_noise is None or self._last_noise <= NOISE_WARN)
        ):
            self.session.noise_alerts += 1
            self.db.insert_event(
                now, "noise", "warning", f"Noise tinggi ({payload.noise_db:.0f} dB)"
            )
        self._last_noise = payload.noise_db
        self._last_presence = presence

        sensors = {
            "lux": payload.lux,
            "noise_db": payload.noise_db,
            "temp_c": payload.temp_c,
            "humidity": payload.humidity,
            "air_quality": payload.air_quality,
            "distance_cm": payload.distance_cm,
            "presence": presence,
        }
        self.latest = sensors
        self.latest_ts = ts
        self.device_id = payload.device_id
        self.ingest_source = source
        self.simulated = payload.simulated
        self._light_pending = True

        self.refresh(now)
        reading = {
            "ts": ts,
            "device_id": payload.device_id,
            "lux": payload.lux,
            "noise_db": payload.noise_db,
            "temp_c": payload.temp_c,
            "humidity": payload.humidity,
            "air_quality": payload.air_quality,
            "distance_cm": payload.distance_cm,
            "presence": presence,
            "on_air": self.on_air,
            "light_pwm": self._commands["light_pwm"],
            "fan": self._commands["fan"],
            "buzzer": self._commands["buzzer"],
            "ready_score": self._state["scores"]["ready"],
            "health_score": self._state["scores"]["health"],
            "fatigue_risk": self._state["scores"]["fatigue_risk"],
            "alerts": self._state["alerts"],
        }
        self.db.insert_reading(reading)

        if self.session.active:
            self.session.add_sample(
                lux=payload.lux,
                noise_db=payload.noise_db,
                temp_c=payload.temp_c,
                humidity=payload.humidity,
                air_quality=payload.air_quality,
                ready=self._state["scores"]["ready"],
                health=self._state["scores"]["health"],
            )

        self._handle_alert_transitions(now)
        return self.current_state()

    def tick(self, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        if self.latest is None:
            self._state = self._empty_state(now)
            return self.current_state()

        if self.session.active:
            if (
                not self._last_presence
                and not self.on_air
                and self.session.absent_since is not None
                and now - self.session.absent_since >= self.settings.session_end_grace_sec
            ):
                self.end_session("absence", now)
            elif self.session.sitting_started_at is None and self._last_presence:
                self.session.sitting_started_at = now

            sitting_sec = self._sitting_sec(now)
            if (
                sitting_sec >= self.settings.break_interval_min * 60
                and (
                    self.session.last_break_reminder == 0
                    or now - self.session.last_break_reminder >= BREAK_REPEAT_SEC
                )
            ):
                self.session.last_break_reminder = now
                self.db.insert_event(
                    now,
                    "break_reminder",
                    "warning",
                    f"Pengingat istirahat setelah {sitting_sec // 60} menit duduk",
                )
        elif self.on_air:
            self._start_session(now, "on_air")

        self.refresh(now)
        active_scenario = self.active_scenario(now)
        if active_scenario != self._scenario_last_published:
            self._scenario_last_published = active_scenario
            try:
                self._publish_scenario(active_scenario)
            except Exception:
                pass
        self._handle_alert_transitions(now)

        if now - self._last_state_publish >= 5:
            self._last_state_publish = now
            self._publish_state()
        return self.current_state()

    def refresh(self, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        if self.latest is None:
            self._state = self._empty_state(now)
            return self._state

        s = self.latest
        sitting_sec = self._sitting_sec(now)
        result = evaluate(
            lux=float(s["lux"]),
            noise_db=float(s["noise_db"]),
            temp_c=float(s["temp_c"]),
            humidity=float(s["humidity"]),
            air_quality=float(s["air_quality"]),
            distance_cm=float(s["distance_cm"]),
            presence=bool(s["presence"]),
            posture_alert_active=self._posture_active,
            sitting_sec=sitting_sec,
            break_interval_min=self.settings.break_interval_min,
        )

        if self.session.active:
            avg = self.session.averages()
            session_minutes = max(0.0, (now - (self.session.started_at or now)) / 60.0)
            fatigue_risk = self.fatigue.predict(
                session_minutes=session_minutes,
                avg_temp=avg["avg_temp"],
                avg_humidity=avg["avg_humidity"],
                avg_air=avg["avg_air"],
                avg_noise=avg["avg_noise"],
                posture_alerts=self.session.posture_alerts,
                breaks=self.session.breaks,
            )
        else:
            fatigue_risk = self.fatigue.predict(
                session_minutes=0,
                avg_temp=float(s["temp_c"]),
                avg_humidity=float(s["humidity"]),
                avg_air=float(s["air_quality"]),
                avg_noise=float(s["noise_db"]),
                posture_alerts=self.session.posture_alerts,
                breaks=self.session.breaks,
            )

        self._update_commands(now, s, update_light=self._light_pending)
        self._light_pending = False
        state = {
            "ts": now,
            "reading_ts": self.latest_ts,
            "device_id": self.device_id,
            "sensors": dict(s),
            "actuators": dict(self._commands),
            "scores": {
                "ready": result["scores"]["ready"],
                "health": result["scores"]["health"],
                "fatigue_risk": fatigue_risk,
            },
            "checklist": result["checklist"],
            "alerts": result["alerts"],
            "session": self.session_info(now),
            "on_air": self.on_air,
            "on_air_source": self.on_air_source,
            "ready_to_live": result["ready_to_live"],
            "simulated": self.simulated,
            "mqtt_connected": self.mqtt_connected,
            "obs_connected": self.obs_connected,
            "ingest_source": self.ingest_source,
            "last_seen_sec_ago": max(0.0, now - (self.latest_ts or now)),
            "scenario": self.active_scenario(now),
            "scenario_until": self.scenario_until,
            "server_version": "0.1.0",
            "fatigue_model": self.fatigue.available,
            "thresholds": {
                "lux_min": 300,
                "lux_max": 1000,
                "noise_max": 45,
                "temp_min": 20,
                "temp_max": 26.5,
                "humidity_min": 40,
                "humidity_max": 60,
                "air_max": 40,
                "distance_min": 50,
                "distance_max": 90,
            },
        }
        self._state = state
        return state

    # -------------------------------------------------------------- commands
    def _update_commands(
        self, now: float, sensors: dict[str, Any], update_light: bool = False
    ) -> None:
        lux = float(sensors["lux"])
        temp = float(sensors["temp_c"])

        if update_light and (self._last_presence or self.on_air):
            error = TARGET_LUX - lux
            if abs(error) > 35:
                delta = max(-18.0, min(18.0, error * 0.18))
                self._light_pwm = max(0.0, min(100.0, self._light_pwm + delta))
            else:
                self._light_pwm = max(0.0, min(100.0, self._light_pwm + error * 0.02))
        self._light_pwm = round(self._light_pwm, 1)

        if temp >= 28.0:
            self._fan = True
        elif temp <= 26.0:
            self._fan = False

        self._buzzer = self._posture_active
        commands = {
            "light_pwm": self._light_pwm,
            "fan": self._fan,
            "buzzer": self._buzzer,
            "on_air_led": self.on_air,
            "on_air": self.on_air,
        }
        changed = (
            self._last_published is None
            or abs(commands["light_pwm"] - self._last_published.get("light_pwm", -1)) >= 1.0
            or commands["fan"] != self._last_published.get("fan")
            or commands["buzzer"] != self._last_published.get("buzzer")
            or commands["on_air_led"] != self._last_published.get("on_air_led")
        )
        self._commands = commands
        if changed:
            self._last_published = dict(commands)
            try:
                self._publish_command({**commands, "ts": now})
            except Exception as exc:  # pragma: no cover - tergantung broker
                log.warning("Gagal publish command MQTT: %s", exc)

    def _publish_state(self) -> None:
        # State topic berguna untuk OLED / debug, tidak wajib untuk dashboard.
        payload = {
            "ts": self._state.get("ts"),
            "scores": self._state.get("scores"),
            "on_air": self.on_air,
            "actuators": self._commands,
            "scenario": self.active_scenario(time.time()),
        }
        try:
            self._publish_state_cb(payload)
        except Exception:
            pass

    # ------------------------------------------------------------- session
    def _start_session(self, now: float, reason: str) -> None:
        if self.session.active:
            return
        self.session = SessionTracker(
            active=True,
            started_at=now,
            presence_since=now if self._last_presence else None,
            sitting_started_at=now,
        )
        self.db.insert_event(now, "session_start", "info", f"Sesi dimulai ({reason})")
        log.info("Session started (%s)", reason)

    def end_session(self, reason: str = "manual", now: float | None = None) -> dict[str, Any] | None:
        now = time.time() if now is None else now
        if not self.session.active or self.session.started_at is None:
            return None
        duration = max(0.0, now - self.session.started_at)
        avg = self.session.averages()
        summary = {
            "started_at": self.session.started_at,
            "ended_at": now,
            "duration_sec": round(duration, 1),
            "avg_temp": round(avg["avg_temp"], 2),
            "avg_humidity": round(avg["avg_humidity"], 2),
            "avg_lux": round(avg["avg_lux"], 1),
            "avg_noise": round(avg["avg_noise"], 1),
            "peak_noise": round(avg["peak_noise"], 1),
            "posture_alerts": self.session.posture_alerts,
            "noise_alerts": self.session.noise_alerts,
            "breaks": self.session.breaks,
            "ready_score": round(avg["avg_ready"], 1),
            "health_score": round(avg["avg_health"], 1),
            "reason": reason,
            "details": {
                "started_at": self.session.started_at,
                "ended_at": now,
                "reason": reason,
            },
        }
        self.db.insert_session(summary)
        self.db.insert_event(now, "session_end", "info", f"Sesi selesai ({reason})")
        self.last_summary = summary
        log.info("Session ended: %.0f sec (%s)", duration, reason)
        try:
            self.notifier.session_summary(summary)
        except Exception as exc:  # pragma: no cover
            log.warning("Gagal kirim ringkasan sesi ke Discord: %s", exc)

        self.session = SessionTracker()
        self._posture_since = None
        self._posture_active = False
        self.refresh(now)
        return summary

    def mark_break(self, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        self.session.breaks += 1
        self.session.sitting_started_at = now
        self.session.last_break_reminder = now
        self.db.insert_event(now, "break", "info", "Istirahat dikonfirmasi")
        self.refresh(now)
        return self.current_state()

    def session_info(self, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        active = self.session.active and self.session.started_at is not None
        duration = int(now - self.session.started_at) if active else 0
        return {
            "active": active,
            "started_at": self.session.started_at,
            "duration_sec": duration,
            "on_air": self.on_air,
            "breaks": self.session.breaks,
            "posture_alerts": self.session.posture_alerts,
            "noise_alerts": self.session.noise_alerts,
            "sitting_sec": self._sitting_sec(now) if active else 0,
        }

    def _sitting_sec(self, now: float) -> int:
        if not self.session.active or self.session.sitting_started_at is None:
            return 0
        return max(0, int(now - self.session.sitting_started_at))

    # --------------------------------------------------------------- on air
    def set_on_air(self, active: bool, source: str = "manual") -> dict[str, Any]:
        now = time.time()
        if active == self.on_air:
            return self.current_state()
        self.on_air = bool(active)
        self.on_air_source = source if active else "none"
        if active and not self.session.active:
            self._start_session(now, source)
        if not active and self.session.active and not self._last_presence:
            self.session.absent_since = now
        self.db.insert_event(
            now,
            "on_air",
            "info",
            f"ON AIR {'menyala' if active else 'mati'} ({source})",
        )
        try:
            self.notifier.on_air(active, self._state.get("scores", {}).get("ready", 0))
        except Exception as exc:  # pragma: no cover
            log.warning("Gagal kirim status ON AIR ke Discord: %s", exc)
        self.refresh(now)
        self._publish_command({**self._commands, "on_air": self.on_air, "ts": now})
        return self.current_state()

    # ------------------------------------------------------------- scenario
    def set_scenario(self, scenario: str, duration_sec: int = 45) -> dict[str, Any]:
        now = time.time()
        if scenario == "auto":
            self.scenario = "auto"
            self.scenario_until = None
        else:
            self.scenario = scenario
            self.scenario_until = now + max(5, duration_sec)
        self.db.insert_event(now, "scenario", "info", f"Scenario: {scenario}")
        self._scenario_last_published = scenario
        try:
            self._publish_scenario(scenario)
        except Exception as exc:  # pragma: no cover
            log.warning("Gagal publish scenario: %s", exc)
        self.refresh(now)
        return self.current_state()

    def active_scenario(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if self.scenario != "auto" and self.scenario_until and now > self.scenario_until:
            self.scenario = "auto"
            self.scenario_until = None
        return self.scenario

    # --------------------------------------------------------------- alerts
    def _handle_alert_transitions(self, now: float) -> None:
        current = {a["id"] for a in self._state.get("alerts", [])}
        new_ids = current - self._active_alert_ids
        self._active_alert_ids = current
        for alert in self._state.get("alerts", []):
            if alert["id"] not in new_ids:
                continue
            self.db.insert_event(now, alert["id"], alert["severity"], alert["message"])
            try:
                self.notifier.alert(alert)
            except Exception as exc:  # pragma: no cover
                log.warning("Gagal kirim alert ke Discord: %s", exc)

    # ----------------------------------------------------------------- state
    def current_state(self) -> dict[str, Any]:
        return copy.deepcopy(self._state)

    def status(self) -> dict[str, Any]:
        now = time.time()
        return {
            "ok": True,
            "version": "0.1.0",
            "uptime_sec": 0,
            "mqtt_connected": self.mqtt_connected,
            "obs_connected": self.obs_connected,
            "last_seen_sec_ago": (
                max(0.0, now - self.latest_ts) if self.latest_ts is not None else None
            ),
            "db_path": str(self.settings.db_path),
            "fatigue_model": self.fatigue.available,
            "scenario": self.active_scenario(now),
        }

    def _empty_state(self, now: float) -> dict[str, Any]:
        return {
            "ts": now,
            "reading_ts": None,
            "device_id": None,
            "sensors": None,
            "actuators": {
                "light_pwm": self._light_pwm,
                "fan": self._fan,
                "buzzer": self._buzzer,
                "on_air_led": self.on_air,
            },
            "scores": {"ready": 0, "health": 0, "fatigue_risk": 0},
            "checklist": [],
            "alerts": [
                {
                    "id": "no_data",
                    "severity": "info",
                    "message": "Menunggu data sensor",
                    "hint": "Jalankan simulator atau hubungkan ESP32 ke MQTT.",
                    "ts": now,
                }
            ],
            "session": {
                "active": False,
                "started_at": None,
                "duration_sec": 0,
                "on_air": self.on_air,
                "breaks": 0,
                "posture_alerts": 0,
                "noise_alerts": 0,
                "sitting_sec": 0,
            },
            "on_air": self.on_air,
            "on_air_source": self.on_air_source,
            "ready_to_live": False,
            "simulated": False,
            "mqtt_connected": self.mqtt_connected,
            "obs_connected": self.obs_connected,
            "ingest_source": None,
            "last_seen_sec_ago": None,
            "scenario": self.active_scenario(now),
            "scenario_until": self.scenario_until,
            "server_version": "0.1.0",
            "fatigue_model": self.fatigue.available,
            "thresholds": {
                "lux_min": 300,
                "lux_max": 1000,
                "noise_max": 45,
                "temp_min": 20,
                "temp_max": 26.5,
                "humidity_min": 40,
                "humidity_max": 60,
                "air_max": 40,
                "distance_min": 50,
                "distance_max": 90,
            },
        }
