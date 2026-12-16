"""Uplink ThingSpeak untuk StreamSense.

Kirim sensor + hasil ML (skor ready/health/fatigue) ke channel
https://thingspeak.mathworks.com/channels/3618824/private_show

Field channel "Streamsense" (Final Project IOT Kelompok 9):
  field1 = Suhu          (temp_c)
  field2 = Cahaya        (lux)
  field3 = Suara         (noise_db)
  field4 = Jarak pengguna (distance_cm)
  field5 = Kualitas Udara (air_quality)
  field6 = Deteksi Kehadiran (presence, 1/0)
  status = skor ML: ready/health/fatigue_risk

Rate limit ThingSpeak free: 1 update per >=15 detik, jadi interval
default 20 detik (THINGSPEAK_INTERVAL_SEC).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

log = logging.getLogger(__name__)

UPDATE_URL = "https://api.thingspeak.com/update.json"
TIMEOUT_SEC = 8.0


def _field(value: Any, precision: int = 2) -> str:
    """Bulatkan dan format angka jadi string ringkas untuk ThingSpeak."""
    try:
        return f"{float(value):.{precision}f}"
    except (TypeError, ValueError):
        return ""


class ThingSpeakUploader:
    """Kirim data ke ThingSpeak dari thread terpisah (non-blocking).

    Kalau requests tidak terinstall atau uplink gagal, aplikasi tetap
    jalan normal - ThingSpeak cuma grafik sampingan.
    """

    def __init__(self, settings) -> None:
        self.enabled = bool(settings.thingspeak_enabled)
        self.channel_id = settings.thingspeak_channel_id
        self.write_key = settings.thingspeak_write_key
        self.interval = max(15, settings.thingspeak_interval_sec)
        self._last_sent = 0.0
        self._last_status = "belum kirim"
        self._lock = threading.Lock()
        try:
            import requests  # noqa: F401
            self._requests = requests
        except ImportError:
            self._requests = None
            log.warning("requests tidak terinstall, uplink ThingSpeak tidak aktif.")

    @property
    def available(self) -> bool:
        return self.enabled and self._requests is not None and bool(self.write_key)

    def status(self) -> str:
        return self._last_status

    def maybe_upload(self, state: dict[str, Any]) -> None:
        """Kirim ke ThingSpeak bila sudah lewat interval dan ada data sensor.

        Dipanggil tiap tick (tiap ~1 detik); pengiriman sendiri dijalankan
        di thread supaya tick loop tidak pernah nunggu jaringan.
        """
        if not self.available:
            return
        now = time.time()
        if now - self._last_sent < self.interval:
            return

        sensors = state.get("sensors") or {}
        scores = state.get("scores") or {}
        if not sensors:
            return

        self._last_sent = now
        payload = {
            "api_key": self.write_key,
            "field1": _field(sensors.get("temp_c")),
            "field2": _field(sensors.get("lux"), 0),
            "field3": _field(sensors.get("noise_db"), 1),
            "field4": _field(sensors.get("distance_cm"), 1),
            "field5": _field(sensors.get("air_quality"), 1),
            "field6": "1" if sensors.get("presence") else "0",
            "status": (
                f"ready={scores.get('ready', 0)} "
                f"health={scores.get('health', 0)} "
                f"fatigue={scores.get('fatigue_risk', 0)}"
            ),
        }

        thread = threading.Thread(
            target=self._upload, args=(payload,), daemon=True, name="thingspeak"
        )
        thread.start()

    def _upload(self, payload: dict[str, str]) -> None:
        try:
            response = self._requests.post(UPDATE_URL, data=payload, timeout=TIMEOUT_SEC)
            body = response.text.strip()
            entry = ""
            try:
                import json

                data = json.loads(body)
                entry = str(data.get("entry_id", ""))
            except (ValueError, TypeError):
                entry = body if body.isdigit() else ""
            if response.status_code == 200 and entry:
                with self._lock:
                    self._last_status = f"entry #{entry} @ {time.strftime('%H:%M:%S')}"
                log.info("ThingSpeak update masuk: entry #%s", entry)
            else:
                with self._lock:
                    self._last_status = f"gagal: {body[:60]}"
                log.warning("ThingSpeak gagal: %s %s", response.status_code, body[:120])
        except Exception as exc:  # pragma: no cover - tergantung jaringan
            with self._lock:
                self._last_status = f"error: {exc}"
            log.warning("ThingSpeak error: %s", exc)
