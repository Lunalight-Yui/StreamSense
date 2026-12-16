"""Jembatan MQTT untuk StreamSense.

Topik (default prefix `prefixunikmu/streamsense`):
  sensors   ESP32 -> server, JSON payload sensor
  cmd       server -> ESP32, perintah aktuator
  onair     kompatibel dengan script OBS lama: "ON"/"OFF"
  scenario  server -> simulator, nama skenario
  state     server -> perangkat, ringkasan state (opsional)
"""
from __future__ import annotations

import json
import logging
import ssl
from typing import Any, Callable

from .config import Settings

log = logging.getLogger(__name__)

try:  # paho-mqtt bersifat opsional saat development
    import paho.mqtt.client as mqtt
except Exception:  # pragma: no cover
    mqtt = None  # type: ignore[assignment]


class MqttBridge:
    def __init__(
        self,
        settings: Settings,
        on_sensors: Callable[[dict[str, Any]], None],
        on_onair: Callable[[bool], None],
    ):
        self.settings = settings
        self.on_sensors = on_sensors
        self.on_onair = on_onair
        self.connected = False
        self._client: Any = None
        self._prefix = settings.mqtt_topic_prefix.rstrip("/")
        self._last_onair: bool | None = None

    @property
    def available(self) -> bool:
        return mqtt is not None

    def topic(self, suffix: str) -> str:
        return f"{self._prefix}/{suffix}" if self._prefix else suffix

    def start(self) -> None:
        if not self.settings.mqtt_enabled:
            log.info("MQTT disabled lewat konfigurasi.")
            return
        if mqtt is None:
            log.warning("paho-mqtt belum terinstall, MQTT bridge tidak aktif.")
            return
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.settings.mqtt_client_id,
            clean_session=True,
        )
        if self.settings.mqtt_username:
            client.username_pw_set(self.settings.mqtt_username, self.settings.mqtt_password)
        if self.settings.mqtt_tls:
            client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        self._client = client
        try:
            client.connect_async(self.settings.mqtt_broker, self.settings.mqtt_port, keepalive=30)
            client.loop_start()
            log.info(
                "MQTT connecting ke %s:%s prefix=%s",
                self.settings.mqtt_broker,
                self.settings.mqtt_port,
                self._prefix,
            )
        except Exception as exc:
            log.warning("Gagal memulai MQTT: %s", exc)

    def stop(self) -> None:
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass

    # ------------------------------------------------------------- callbacks
    def _on_connect(self, client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        if getattr(reason_code, "is_failure", False):
            log.warning("MQTT connect gagal: %s", reason_code)
            self.connected = False
            return
        self.connected = True
        for suffix in ("sensors", "onair", "scenario"):
            client.subscribe(self.topic(suffix), qos=0)
        log.info("MQTT terhubung, subscribe ke sensors/onair/scenario")

    def _on_disconnect(self, client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        self.connected = False
        log.info("MQTT terputus: %s", reason_code)

    def _on_message(self, client: Any, userdata: Any, message: Any) -> None:
        topic = message.topic
        raw = message.payload.decode("utf-8", errors="replace").strip()
        try:
            if topic == self.topic("sensors"):
                payload = json.loads(raw)
                if isinstance(payload, dict):
                    self.on_sensors(payload)
                else:
                    log.warning("Payload sensors bukan object: %s", raw[:120])
            elif topic == self.topic("onair"):
                if getattr(message, "retain", False):
                    # Pesan retained lama dari broker publik bisa membuat server
                    # baru tiba-tiba ON AIR. Abaikan; event baru tetap diproses.
                    log.info("Abaikan ON AIR retained lama: %s", raw)
                    return
                self.on_onair(_parse_onair(raw))
            elif topic == self.topic("scenario"):
                # Simulator menangani skenario; server tidak perlu bereaksi.
                pass
        except json.JSONDecodeError:
            log.warning("Payload MQTT bukan JSON valid di %s: %s", topic, raw[:120])
        except Exception as exc:
            log.warning("Gagal memproses MQTT %s: %s", topic, exc)

    # ------------------------------------------------------------- publishing
    def _publish(self, suffix: str, payload: str, retain: bool = False) -> None:
        if self._client is None or not self.connected:
            return
        try:
            self._client.publish(self.topic(suffix), payload, qos=0, retain=retain)
        except Exception as exc:  # pragma: no cover
            log.warning("Gagal publish MQTT %s: %s", suffix, exc)

    def publish_command(self, payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict) or payload.get("kind") == "state":
            return
        clean = {k: v for k, v in payload.items() if k != "kind"}
        self._publish("cmd", json.dumps(clean, separators=(",", ":")))
        on_air = bool(clean.get("on_air", False))
        if self._last_onair is None or on_air != self._last_onair:
            self._last_onair = on_air
            self._publish("onair", "ON" if on_air else "OFF", retain=True)

    def publish_state(self, payload: dict[str, Any]) -> None:
        self._publish("state", json.dumps(payload, separators=(",", ":")), retain=True)

    def publish_scenario(self, scenario: str) -> None:
        self._publish("scenario", scenario)


def _parse_onair(raw: str) -> bool:
    text = raw.strip().lower()
    if text in {"on", "1", "true", "live", "start", "recording", "streaming"}:
        return True
    if text in {"off", "0", "false", "stop"}:
        return False
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return bool(data.get("active", data.get("on_air", False)))
    except json.JSONDecodeError:
        pass
    return False
