"""Simulator sensor StreamSense.

Contoh:
  python -m simulator --mode http --url http://127.0.0.1:8000 --interval 2
  python -m simulator --mode mqtt --broker broker.hivemq.com --prefix prefixunikmu/streamsense
  python -m simulator --scenario dark --mode http
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s simulator: %(message)s")
log = logging.getLogger("simulator")

AUTO_SEQUENCE = [
    "normal",
    "dark",
    "noisy",
    "normal",
    "hot",
    "stuffy",
    "normal",
    "close",
    "bright",
    "normal",
    "absent",
    "normal",
]
AUTO_STEP_SEC = 32

SCENARIOS: dict[str, dict[str, Any]] = {
    "normal": {
        "presence": True,
        "ambient_lux": 260.0,
        "noise": 36.0,
        "temp": 24.0,
        "humidity": 50.0,
        "air": 26.0,
        "distance": 68.0,
    },
    "dark": {
        "presence": True,
        "ambient_lux": 25.0,
        "noise": 35.0,
        "temp": 23.5,
        "humidity": 52.0,
        "air": 28.0,
        "distance": 66.0,
    },
    "bright": {
        "presence": True,
        "ambient_lux": 1600.0,
        "noise": 38.0,
        "temp": 25.0,
        "humidity": 48.0,
        "air": 27.0,
        "distance": 67.0,
    },
    "noisy": {
        "presence": True,
        "ambient_lux": 280.0,
        "noise": 68.0,
        "temp": 24.5,
        "humidity": 51.0,
        "air": 30.0,
        "distance": 70.0,
    },
    "hot": {
        "presence": True,
        "ambient_lux": 300.0,
        "noise": 40.0,
        "temp": 31.5,
        "humidity": 58.0,
        "air": 38.0,
        "distance": 69.0,
    },
    "stuffy": {
        "presence": True,
        "ambient_lux": 270.0,
        "noise": 41.0,
        "temp": 26.0,
        "humidity": 66.0,
        "air": 84.0,
        "distance": 67.0,
    },
    "close": {
        "presence": True,
        "ambient_lux": 290.0,
        "noise": 37.0,
        "temp": 24.0,
        "humidity": 50.0,
        "air": 27.0,
        "distance": 31.0,
    },
    "absent": {
        "presence": False,
        "ambient_lux": 250.0,
        "noise": 31.0,
        "temp": 24.0,
        "humidity": 51.0,
        "air": 28.0,
        "distance": 130.0,
    },
    "live": {
        "presence": True,
        "ambient_lux": 320.0,
        "noise": 54.0,
        "temp": 25.0,
        "humidity": 52.0,
        "air": 31.0,
        "distance": 65.0,
    },
}


def _move(current: float, target: float, alpha: float) -> float:
    return current + (target - current) * alpha


class Simulator:
    def __init__(self, device_id: str, fixed_scenario: str = "auto"):
        self.device_id = device_id
        self.fixed_scenario = fixed_scenario
        self.override_scenario: str | None = None
        self.server_scenario: str | None = None
        self.auto_index = 0
        self.auto_started = time.time()

        self.pwm = 0.0
        self.fan = False
        self.buzzer = False
        self.values = {
            "lux": 300.0,
            "noise_db": 35.0,
            "temp_c": 24.0,
            "humidity": 50.0,
            "air_quality": 28.0,
            "distance_cm": 68.0,
            "presence": True,
        }

    def current_scenario(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        if self.override_scenario and self.override_scenario != "auto":
            return self.override_scenario
        if self.server_scenario and self.server_scenario != "auto":
            return self.server_scenario
        if self.fixed_scenario != "auto":
            return self.fixed_scenario
        if now - self.auto_started >= AUTO_STEP_SEC:
            steps = int((now - self.auto_started) // AUTO_STEP_SEC)
            self.auto_started += steps * AUTO_STEP_SEC
            self.auto_index = (self.auto_index + steps) % len(AUTO_SEQUENCE)
        return AUTO_SEQUENCE[self.auto_index]

    def update(self, now: float | None = None) -> dict[str, Any]:
        now = time.time() if now is None else now
        scenario = self.current_scenario(now)
        cfg = SCENARIOS.get(scenario, SCENARIOS["normal"])

        # Lampu: lux = cahaya ruangan + kontribusi PWM (dengan sedikit noise).
        lux_target = cfg["ambient_lux"] + self.pwm * 5.0
        self.values["lux"] = max(
            0.0, _move(self.values["lux"], lux_target, 0.45) + random.uniform(-8, 8)
        )

        temp_target = cfg["temp"]
        if self.fan:
            temp_target = min(temp_target, 25.0)
        self.values["temp_c"] = _move(self.values["temp_c"], temp_target, 0.06) + random.uniform(-0.04, 0.04)

        self.values["humidity"] = max(
            20.0,
            min(90.0, _move(self.values["humidity"], cfg["humidity"], 0.05) + random.uniform(-0.3, 0.3)),
        )
        self.values["air_quality"] = max(
            0.0,
            min(100.0, _move(self.values["air_quality"], cfg["air"], 0.08) + random.uniform(-0.6, 0.6)),
        )
        self.values["noise_db"] = max(
            0.0,
            _move(self.values["noise_db"], cfg["noise"], 0.5) + random.uniform(-1.8, 1.8),
        )
        self.values["distance_cm"] = max(
            0.0,
            _move(self.values["distance_cm"], cfg["distance"], 0.3) + random.uniform(-1.2, 1.2),
        )
        self.values["presence"] = bool(cfg["presence"])

        return {
            "device_id": self.device_id,
            "ts": now,
            "lux": round(self.values["lux"], 1),
            "noise_db": round(self.values["noise_db"], 2),
            "temp_c": round(self.values["temp_c"], 2),
            "humidity": round(self.values["humidity"], 1),
            "air_quality": round(self.values["air_quality"], 1),
            "distance_cm": round(self.values["distance_cm"], 1),
            "presence": self.values["presence"],
            "simulated": True,
            "firmware": "streamsense-simulator/0.1",
            "scenario": scenario,
        }


class HttpRunner:
    def __init__(self, url: str, interval: float, once: bool = False):
        self.url = url.rstrip("/")
        self.interval = interval
        self.once = once
        self.session = requests.Session()

    def _get_state(self) -> dict[str, Any] | None:
        try:
            response = self.session.get(f"{self.url}/api/state", timeout=3)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            log.warning("Server belum bisa dihubungi: %s", exc)
            return None

    def run(self, sim: Simulator) -> int:
        last_warn = 0.0
        posted = 0
        while True:
            state = self._get_state()
            if state is not None:
                actuators = state.get("actuators") or {}
                sim.pwm = float(actuators.get("light_pwm", sim.pwm) or 0)
                sim.fan = bool(actuators.get("fan", sim.fan))
                sim.buzzer = bool(actuators.get("buzzer", sim.buzzer))
                sim.server_scenario = state.get("scenario") or "auto"
            payload = sim.update()
            if state is not None:
                try:
                    response = self.session.post(f"{self.url}/api/ingest", json=payload, timeout=4)
                    response.raise_for_status()
                    posted += 1
                    if posted % 10 == 0:
                        scores = response.json().get("scores", {})
                        log.info(
                            "scenario=%s lux=%.0f noise=%.0f temp=%.1f air=%.0f dist=%.0f ready=%s health=%s",
                            payload.get("scenario"),
                            payload["lux"],
                            payload["noise_db"],
                            payload["temp_c"],
                            payload["air_quality"],
                            payload["distance_cm"],
                            scores.get("ready"),
                            scores.get("health"),
                        )
                except requests.RequestException as exc:
                    now = time.time()
                    if now - last_warn > 10:
                        last_warn = now
                        log.warning("Gagal kirim sensor: %s", exc)
            elif self.once:
                log.error("Server tidak tersedia: %s", self.url)
                return 1
            if self.once:
                return 0 if state is not None else 1
            time.sleep(self.interval)


class MqttRunner:
    def __init__(
        self,
        broker: str,
        port: int,
        prefix: str,
        interval: float,
        once: bool = False,
        username: str = "",
        password: str = "",
    ):
        self.broker = broker
        self.port = port
        self.prefix = prefix.rstrip("/")
        self.interval = interval
        self.once = once
        self.username = username
        self.password = password
        self.client: Any = None

    def _topic(self, suffix: str) -> str:
        return f"{self.prefix}/{suffix}" if self.prefix else suffix

    def run(self, sim: Simulator) -> int:
        try:
            import paho.mqtt.client as mqtt
        except Exception:
            log.error("paho-mqtt belum terinstall. Jalankan ./setup.sh atau pakai --mode http.")
            return 1

        def on_connect(client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
            if getattr(reason_code, "is_failure", False):
                log.error("MQTT connect gagal: %s", reason_code)
                return
            log.info("MQTT terhubung ke %s:%s", self.broker, self.port)
            client.subscribe(self._topic("cmd"))
            client.subscribe(self._topic("scenario"))

        def on_message(client: Any, userdata: Any, message: Any) -> None:
            raw = message.payload.decode("utf-8", errors="replace").strip()
            try:
                if message.topic == self._topic("cmd"):
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        if "light_pwm" in data:
                            sim.pwm = float(data["light_pwm"])
                        if "fan" in data:
                            sim.fan = bool(data["fan"])
                        if "buzzer" in data:
                            sim.buzzer = bool(data["buzzer"])
                elif message.topic == self._topic("scenario"):
                    sim.override_scenario = raw
            except Exception as exc:
                log.warning("Pesan MQTT tidak valid: %s", exc)

        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"streamsense-sim-{os.getpid()}",
            clean_session=True,
        )
        if self.username:
            client.username_pw_set(self.username, self.password)
        client.on_connect = on_connect
        client.on_message = on_message
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client = client
        client.connect_async(self.broker, self.port, keepalive=30)
        client.loop_start()

        try:
            while True:
                payload = sim.update()
                client.publish(self._topic("sensors"), json.dumps(payload), qos=0)
                if self.once:
                    time.sleep(0.5)
                    return 0
                time.sleep(self.interval)
        except KeyboardInterrupt:
            return 0
        finally:
            client.loop_stop()
            client.disconnect()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulator sensor StreamSense")
    parser.add_argument("--mode", choices=["http", "mqtt"], default="http")
    parser.add_argument("--url", default=os.getenv("SIM_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--broker", default=os.getenv("MQTT_BROKER", "broker.hivemq.com"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    parser.add_argument(
        "--prefix", default=os.getenv("MQTT_TOPIC_PREFIX", "prefixunikmu/streamsense")
    )
    parser.add_argument("--username", default=os.getenv("MQTT_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("MQTT_PASSWORD", ""))
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--device-id", default="streamsense-sim")
    parser.add_argument(
        "--scenario",
        default="auto",
        choices=["auto", "normal", "dark", "bright", "noisy", "hot", "stuffy", "close", "absent", "live"],
    )
    parser.add_argument("--once", action="store_true", help="Kirim satu bacaan lalu keluar")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sim = Simulator(args.device_id, fixed_scenario=args.scenario)
    log.info(
        "Simulator start: mode=%s scenario=%s device=%s",
        args.mode,
        args.scenario,
        args.device_id,
    )
    if args.mode == "http":
        return HttpRunner(args.url, max(0.5, args.interval), once=args.once).run(sim)
    return MqttRunner(
        args.broker,
        args.port,
        args.prefix,
        max(0.5, args.interval),
        once=args.once,
        username=args.username,
        password=args.password,
    ).run(sim)


if __name__ == "__main__":
    sys.exit(main())
