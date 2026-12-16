"""Integrasi OBS WebSocket v5 (obsws-python).

OBS WebSocket harus di-enable dulu:
Tools -> WebSocket Server Settings -> Enable WebSocket server.

Tanggung jawab modul ini:
  1. Deteksi OBS nyala/mati (poll koneksi WebSocket).
     - OBS nyala  -> webhook "obs open -> this application ready to open too"
     - OBS mati   -> webhook "obs offline, back to sleep" + vision otomatis OFF
  2. Event Start Streaming / Start Recording -> on_air setelah delay 5 detik
     (jangan spam deteksi di detik pertama, timer OBS baru 00:00:01).
  3. Sumber kamera untuk vision check: screenshot scene OBS
     (GetScreenshot) - jadi gak perlu webcam lokal; yang kelihatan di
     canvas OBS = input yang dianalisis.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from .config import Settings

log = logging.getLogger(__name__)


class ObsBridge:
    def __init__(self, settings: Settings, on_onair: Callable[[bool], None]):
        self.settings = settings
        self.on_onair = on_onair
        self.connected = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._streaming = False
        self._recording = False
        # delay 5 detik setelah Start Streaming / Start Recording sebelum
        # on_air aktif: OBS butuh waktu buffer/warm-up.
        self._armed_since: dict[str, float] = {}
        # notifikasi OBS open/offline (webhook error, anti-spam)
        self._obs_state_hook: Callable[[bool], None] | None = None
        self._notified_state: bool | None = None

    def set_state_hook(self, hook: Callable[[bool], None]) -> None:
        """Hook dipanggil saat OBS nyala (True) / mati (False)."""
        self._obs_state_hook = hook

    # ------------------------------------------------------------------ api
    def current_scene_screenshot(self) -> Any:
        """Screenshot scene aktif OBS (dict {'image_b64': base64 PNG}).

        Return None kalau OBS mati / gagal. Ini sumber kamera vision check:
        Video Capture Device yang ada di scene aktif ikut ke-screenshot,
        jadi yang dianalisis persis apa yang user lihat di canvas OBS.
        """
        try:
            req = self._req()
            scene = self._current_scene_name(req)
            resp = req.get_source_screenshot(scene, "png", 640, 360, -1)
            data = getattr(resp, "image_data", None)  # "data:image/png;base64,...."
            if not data:
                return None
            if "," in data:
                data = data.split(",", 1)[1]
            return {"image_b64": data}
        except Exception as exc:
            log.warning("Screenshot OBS gagal: %s", exc)
            return None

    def _current_scene_name(self, req: Any) -> str:
        resp = req.get_current_program_scene()
        # obs-websocket 5.x: currentProgramSceneName (5.4+ juga menambah sceneName)
        name = getattr(resp, "current_program_scene_name", None) or getattr(resp, "scene_name", None)
        if not name:
            raise RuntimeError("Respons GetCurrentProgramScene tidak berisi nama scene")
        return str(name)

    def _req(self) -> Any:
        from obsws_python import ReqClient

        return ReqClient(
            host=self.settings.obs_host,
            port=self.settings.obs_port,
            password=self.settings.obs_password or None,
            timeout=5,
        )

    def video_capture_devices(self) -> list[str]:
        """Daftar input 'Video Capture Device' (dng_capture) di semua scene."""
        try:
            req = self._req()
            scenes = [s["sceneName"] for s in req.get_scene_list().scenes]
            devices: list[str] = []
            for name in scenes:
                try:
                    items = req.get_scene_item_list(name).scene_items
                    for it in items:
                        kind = str(it.get("inputKind", ""))
                        if kind == "dshow_input":
                            devices.append(f"{name}: {it['sourceName']}")
                except Exception:
                    pass
            return devices
        except Exception as exc:
            log.debug("Gagal ambil daftar capture device: %s", exc)
            return []

    def capture_status(self) -> dict[str, Any]:
        """Info scene aktif + apakah ada Video Capture Device yang kebuka."""
        try:
            req = self._req()
            scene = self._current_scene_name(req)
            items = req.get_scene_item_list(scene).scene_items
            cams = [
                str(it["sourceName"])
                for it in items
                if str(it.get("inputKind", "")) == "dshow_input"
            ]
            return {
                "scene": scene,
                "camera_sources": cams,
                "camera_visible": bool(cams),
            }
        except Exception as exc:
            return {"scene": None, "camera_sources": [], "camera_visible": False,
                    "error": str(exc)}

    def start(self) -> None:
        if not self.settings.obs_enabled:
            log.info("OBS integration disabled (OBS_ENABLED=false).")
            return
        self._thread = threading.Thread(target=self._run, name="obs-bridge", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _notify_state(self, open_: bool) -> None:
        """Panggil hook saat state OBS berubah (nyala<->mati)."""
        if self._notified_state is not None and self._notified_state == open_:
            return  # tidak ada perubahan, jangan spam
        self._notified_state = open_
        if self._obs_state_hook is None:
            return
        try:
            self._obs_state_hook(open_)
        except Exception as exc:  # pragma: no cover
            log.warning("State hook OBS gagal: %s", exc)

    def _fire(self) -> None:
        active = self._streaming or self._recording
        try:
            self.on_onair(active)
        except Exception as exc:  # pragma: no cover
            log.warning("Callback OBS gagal: %s", exc)

    def _arm(self, kind: str, active: bool) -> None:
        """Start/stop delay untuk streaming & recording (masing-masing)."""
        if active:
            if kind not in self._armed_since:
                self._armed_since[kind] = time.time()
                log.info("OBS %s dimulai - menunggu %s detik sebelum deteksi aktif",
                         kind, self.settings.obs_start_delay_sec)
                threading.Thread(
                    target=self._wait_and_fire, args=(kind,), daemon=True
                ).start()
        else:
            self._armed_since.pop(kind, None)

    def _wait_and_fire(self, kind: str) -> None:
        delay = max(0, self.settings.obs_start_delay_sec)
        if self._stop.wait(delay):
            return
        if kind in self._armed_since:
            log.info("OBS %s aktif setelah delay %ss - deteksi dimulai", kind, delay)
            self._fire()

    # ------------------------------------------------------------------ run
    def _run(self) -> None:
        try:
            from obsws_python import EventClient, ReqClient  # noqa: F401
        except Exception as exc:  # pragma: no cover
            log.warning("obsws-python tidak tersedia: %s", exc)
            return

        while not self._stop.is_set():
            event_client: Any = None
            try:
                event_client = EventClient(
                    host=self.settings.obs_host,
                    port=self.settings.obs_port,
                    password=self.settings.obs_password or None,
                    timeout=5,
                )
                event_client.callback.register(self.on_stream_state_changed)
                event_client.callback.register(self.on_record_state_changed)
                self.connected = True
                log.info("OBS WebSocket terhubung di %s:%s", self.settings.obs_host, self.settings.obs_port)
                self._notify_state(True)

                # Ambil state awal supaya dashboard benar walau event belum datang.
                try:
                    req = self._req()
                    self._streaming = bool(req.get_stream_status().output_active)
                    self._recording = bool(req.get_record_status().output_active)
                    # server start pas OBS sudah live: anggap sudah warm-up
                    if self._streaming:
                        self._armed_since.setdefault("stream", time.time() - 999)
                    if self._recording:
                        self._armed_since.setdefault("record", time.time() - 999)
                    self._fire()
                except Exception as exc:
                    log.debug("Gagal query status awal OBS: %s", exc)

                while not self._stop.is_set():
                    time.sleep(1)
                    # Cek koneksi secara berkala; EventClient tidak selalu raise saat putus.
                    if int(time.time()) % 10 == 0:
                        try:
                            req = self._req()
                            self._streaming = bool(req.get_stream_status().output_active)
                            self._recording = bool(req.get_record_status().output_active)
                        except Exception:
                            raise
            except Exception as exc:
                self.connected = False
                self._notify_state(False)  # OBS mati / gak bisa konek
                log.info("OBS belum tersedia: %s (retry 15 detik)", exc)
                if self._stop.wait(15):
                    break
            finally:
                self.connected = False
                try:
                    if event_client is not None:
                        event_client.disconnect()
                except Exception:
                    pass

    def on_stream_state_changed(self, data: Any) -> None:
        active = bool(getattr(data, "output_active", False))
        self._streaming = active
        log.info("OBS stream active=%s", self._streaming)
        if active:
            # baru mulai: tunda on_air 5 detik (jangan spam di 00:00:01)
            self._arm("stream", True)
        else:
            self._armed_since.pop("stream", None)
            self._fire()

    def on_record_state_changed(self, data: Any) -> None:
        active = bool(getattr(data, "output_active", False))
        self._recording = active
        log.info("OBS record active=%s", self._recording)
        if active:
            self._arm("record", True)
        else:
            self._armed_since.pop("record", None)
            self._fire()