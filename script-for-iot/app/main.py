"""Aplikasi FastAPI StreamSense."""
from __future__ import annotations

import asyncio
import contextlib
import csv
import io
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from .config import BASE_DIR, Settings, settings as default_settings
from .db import Database
from .discord_notify import DiscordNotifier
from .fatigue import FatigueModel
from .models import OnAirRequest, ScenarioRequest, SensorReading, SessionStopRequest
from .mqtt_bridge import MqttBridge
from .obs_bridge import ObsBridge
from .state import StreamStateManager
from .thingspeak import ThingSpeakUploader
from .vision import VisionChecker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("streamsense")

STATIC_DIR = BASE_DIR / "static"


class WebSocketHub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.clients.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.clients.discard(websocket)

    async def broadcast(self, state: dict[str, Any]) -> None:
        if not self.clients:
            return
        payload = json.dumps(state, separators=(",", ":"), default=str)
        stale: list[WebSocket] = []
        for client in list(self.clients):
            try:
                await client.send_text(payload)
            except Exception:
                stale.append(client)
        for client in stale:
            self.disconnect(client)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or default_settings
    hub = WebSocketHub()
    started_at = time.time()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(cfg.db_path)
        fatigue = FatigueModel(cfg.ml_model_path)
        notifier = DiscordNotifier(cfg)
        thingspeak = ThingSpeakUploader(cfg)
        vision = VisionChecker(cfg)

        bridge_holder: dict[str, Any] = {}

        def publish_command(payload: dict[str, Any]) -> None:
            bridge = bridge_holder.get("bridge")
            if bridge is not None:
                bridge.publish_command(payload)

        def publish_scenario(name: str) -> None:
            bridge = bridge_holder.get("bridge")
            if bridge is not None:
                bridge.publish_scenario(name)

        def publish_state(payload: dict[str, Any]) -> None:
            bridge = bridge_holder.get("bridge")
            if bridge is not None:
                bridge.publish_state(payload)

        manager = StreamStateManager(
            cfg,
            db,
            fatigue,
            notifier,
            publish_command=publish_command,
            publish_scenario=publish_scenario,
            publish_state=publish_state,
        )

        loop = asyncio.get_running_loop()

        async def handle_ingest(payload: dict[str, Any], source: str) -> dict[str, Any] | None:
            try:
                reading = SensorReading(**payload)
            except ValidationError as exc:
                log.warning("Payload sensor tidak valid (%s): %s", source, exc)
                return None
            state = manager.ingest(reading, source)
            await hub.broadcast(state)
            return state

        async def handle_onair(active: bool, source: str) -> dict[str, Any]:
            state = manager.set_on_air(active, source)
            await hub.broadcast(state)
            return state

        def mqtt_sensors(payload: dict[str, Any]) -> None:
            try:
                asyncio.run_coroutine_threadsafe(handle_ingest(payload, "mqtt"), loop)
            except RuntimeError:
                pass

        def mqtt_onair(active: bool) -> None:
            try:
                asyncio.run_coroutine_threadsafe(handle_onair(active, "mqtt"), loop)
            except RuntimeError:
                pass

        def obs_onair(active: bool) -> None:
            try:
                asyncio.run_coroutine_threadsafe(handle_onair(active, "obs"), loop)
            except RuntimeError:
                pass
            # Vision check: kamera hanya jalan saat OBS live/recording.
            vision_set_active(active)

        # ------------------------------------------------------------ vision
        # Sumber kamera: screenshot scene aktif OBS (Video Capture Device di
        # scene ikut ke-analisis). Vision hanya jalan saat OBS live/recording.
        vision_state: dict[str, Any] = {"active": False, "thread": None, "stop": False}

        def obs_state_hook(open_: bool) -> None:
            if open_:
                # OBS nyala -> aplikasi siap deteksi
                notifier.device_error(
                    "obs-state", "obs open -> this application ready to open too"
                )
                log.info("OBS open -> vision application ready")
            else:
                # OBS mati -> back to sleep + vision off otomatis
                notifier.device_error(
                    "obs-state", "obs offline, back to sleep"
                )
                log.info("OBS offline -> vision application sleeps")
            vision_set_active(False)

        def vision_alerts_to_loop(reports: list[dict[str, Any]]) -> None:
            async def _run() -> None:
                for rep in reports:
                    db.insert_event(rep["ts"], rep["id"], rep["severity"], rep["message"])
                    notifier.alert(rep)
            try:
                asyncio.run_coroutine_threadsafe(_run(), loop)
            except RuntimeError:
                pass

        def vision_loop() -> None:
            import base64
            import cv2 as _cv2
            import numpy as np

            log.info("Vision loop siap (menunggu OBS live).")
            frame_interval = 0.5  # 2 fps cukup untuk hold 3 detik
            next_frame = 0.0
            obs_error_reported = 0.0
            while not vision_state["stop"]:
                if not vision_state["active"]:
                    time.sleep(0.5)
                    continue
                now = time.time()
                if now < next_frame:
                    time.sleep(0.05)
                    continue
                next_frame = now + frame_interval
                try:
                    img_b64 = obs.current_scene_screenshot()
                    if not img_b64:
                        # OBS mati mendadak pas live -> lapor sekali per 5 menit
                        if now - obs_error_reported > 300:
                            obs_error_reported = now
                            notifier.device_error(
                                "obs-capture", "Gagal ambil screenshot OBS saat live"
                            )
                        time.sleep(2.0)
                        continue
                    data = img_b64.get("image_b64") if isinstance(img_b64, dict) else img_b64
                    if not data:
                        time.sleep(2.0)
                        continue
                    frame = _cv2.imdecode(
                        np.frombuffer(base64.b64decode(data), np.uint8),
                        _cv2.IMREAD_COLOR,
                    )
                    if frame is None:
                        time.sleep(2.0)
                        continue
                    vision.process_frame(frame)
                    reports = vision.consume_reports()
                    if reports:
                        vision_alerts_to_loop(reports)
                except Exception as exc:  # pragma: no cover
                    if now - obs_error_reported > 300:
                        obs_error_reported = now
                        notifier.device_error("vision-check", f"Vision check error: {exc}")
                    time.sleep(2.0)
            log.info("Vision loop berhenti.")

        def vision_set_active(active: bool) -> None:
            vision_state["active"] = bool(
                active and cfg.vision_enabled and vision.available
            )
            if vision_state["active"]:
                log.info("OBS live -> vision check ON (source: screenshot OBS)")
            elif active:
                log.info("Vision check diminta ON tapi tidak tersedia.")

        def vision_startup() -> None:
            if not (cfg.vision_enabled and vision.available):
                log.info("Vision check tidak aktif (VISION_ENABLED=false atau OpenCV tidak ada).")
                return
            if vision_state["thread"] is None:
                import threading as _threading

                vision_state["thread"] = _threading.Thread(
                    target=vision_loop, daemon=True, name="vision"
                )
                vision_state["thread"].start()

        bridge = MqttBridge(cfg, mqtt_sensors, mqtt_onair)
        obs = ObsBridge(cfg, obs_onair)
        obs.set_state_hook(obs_state_hook)
        bridge_holder["bridge"] = bridge

        app.state.settings = cfg
        app.state.db = db
        app.state.fatigue = fatigue
        app.state.notifier = notifier
        app.state.manager = manager
        app.state.bridge = bridge
        app.state.obs = obs
        app.state.hub = hub
        app.state.started_at = started_at
        app.state.thingspeak = thingspeak

        db.prune(cfg.retention_days)
        bridge.start()
        obs.start()
        vision_startup()

        async def tick_loop() -> None:
            while True:
                await asyncio.sleep(1)
                try:
                    manager.mqtt_connected = bridge.connected
                    manager.obs_connected = obs.connected
                    state = manager.tick()
                    # ThingSpeak: sensor + skor ML ke channel 3618824 (tiap 20 detik)
                    thingspeak.maybe_upload(state)
                    await hub.broadcast(state)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # pragma: no cover
                    log.exception("Tick error: %s", exc)

        async def prune_loop() -> None:
            while True:
                await asyncio.sleep(3600)
                try:
                    removed = db.prune(cfg.retention_days)
                    if removed:
                        log.info("Prune: %s row lama dihapus", removed)
                except Exception as exc:  # pragma: no cover
                    log.warning("Prune gagal: %s", exc)

        tasks = [asyncio.create_task(tick_loop()), asyncio.create_task(prune_loop())]
        log.info("StreamSense siap di http://%s:%s", cfg.host, cfg.port)
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            obs.stop()
            bridge.stop()
            db.close()
            log.info("StreamSense berhenti.")

    app = FastAPI(
        title="StreamSense",
        description="Dashboard monitoring studio untuk streamer dan kreator.",
        version="0.1.0",
        lifespan=lifespan,
    )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def manager() -> StreamStateManager:
        return app.state.manager

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, Any]:
        m = manager()
        status = m.status()
        status["uptime_sec"] = int(time.time() - started_at)
        status["discord_enabled"] = bool(app.state.notifier.enabled)
        status["obs_enabled"] = bool(cfg.obs_enabled)
        status["mqtt_enabled"] = bool(cfg.mqtt_enabled)
        status["mqtt_broker"] = cfg.mqtt_broker
        status["topic_prefix"] = cfg.mqtt_topic_prefix
        status["thingspeak_enabled"] = bool(app.state.thingspeak.enabled)
        status["thingspeak_status"] = app.state.thingspeak.status()
        return status

    @app.get("/api/config")
    async def public_config() -> dict[str, Any]:
        return {
            "version": "0.1.0",
            "mqtt": {
                "enabled": cfg.mqtt_enabled,
                "broker": cfg.mqtt_broker,
                "port": cfg.mqtt_port,
                "topic_prefix": cfg.mqtt_topic_prefix,
            },
            "obs": {"enabled": cfg.obs_enabled, "host": cfg.obs_host, "port": cfg.obs_port},
            "discord": {"enabled": bool(app.state.notifier.enabled)},
            "session": {
                "break_interval_min": cfg.break_interval_min,
                "posture_hold_sec": cfg.posture_hold_sec,
            },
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

    @app.get("/api/state")
    async def state() -> dict[str, Any]:
        return manager().current_state()

    @app.get("/api/history")
    async def history(
        minutes: int = Query(default=15, ge=1, le=1440),
        limit: int = Query(default=240, ge=10, le=2000),
    ) -> dict[str, Any]:
        rows = app.state.db.history(minutes=minutes, max_points=limit)
        return {"minutes": minutes, "count": len(rows), "points": rows}

    @app.get("/api/events")
    async def events(limit: int = Query(default=30, ge=1, le=200)) -> dict[str, Any]:
        return {"events": app.state.db.recent_events(limit)}

    @app.get("/api/sessions")
    async def sessions(limit: int = Query(default=10, ge=1, le=100)) -> dict[str, Any]:
        return {"sessions": app.state.db.session_history(limit)}

    @app.get("/api/session/current")
    async def current_session() -> dict[str, Any]:
        return manager().current_state()["session"]

    @app.post("/api/ingest")
    async def ingest(reading: SensorReading) -> dict[str, Any]:
        st = manager().ingest(reading, "http")
        await hub.broadcast(st)
        return {"ok": True, "ts": st["ts"], "scores": st["scores"], "alerts": st["alerts"]}

    @app.post("/api/onair")
    async def onair(body: OnAirRequest) -> dict[str, Any]:
        st = manager().set_on_air(body.active, body.source or "manual")
        await hub.broadcast(st)
        return st

    @app.post("/api/session/stop")
    async def stop_session(body: SessionStopRequest) -> dict[str, Any]:
        summary = manager().end_session(body.reason)
        if summary is None:
            raise HTTPException(status_code=409, detail="Tidak ada sesi aktif.")
        await hub.broadcast(manager().current_state())
        return {"ok": True, "summary": summary}

    @app.post("/api/session/break")
    async def session_break() -> dict[str, Any]:
        st = manager().mark_break()
        await hub.broadcast(st)
        return st

    @app.post("/api/demo/scenario")
    async def set_scenario(body: ScenarioRequest) -> dict[str, Any]:
        st = manager().set_scenario(body.scenario, body.duration_sec)
        await hub.broadcast(st)
        return st

    @app.get("/api/demo/scenario")
    async def get_scenario() -> dict[str, Any]:
        m = manager()
        return {"scenario": m.active_scenario(), "until": m.scenario_until}

    @app.post("/api/test/discord")
    async def test_discord() -> dict[str, Any]:
        ok, message = await asyncio.to_thread(app.state.notifier.test)
        return {"ok": ok, "message": message}

    @app.get("/api/obs/status")
    async def obs_status() -> dict[str, Any]:
        """Scene aktif + Video Capture Device yang kebuka di OBS."""
        obs = app.state.obs
        info = obs.capture_status()
        info["connected"] = obs.connected
        info["streaming"] = obs._streaming
        info["recording"] = obs._recording
        return info

    @app.get("/api/export.csv")
    async def export_csv(minutes: int = Query(default=60, ge=1, le=1440)) -> Response:
        rows = app.state.db.range_rows(minutes=minutes)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "timestamp",
                "epoch",
                "device_id",
                "lux",
                "noise_db",
                "temp_c",
                "humidity",
                "air_quality",
                "distance_cm",
                "presence",
                "on_air",
                "ready_score",
                "health_score",
                "fatigue_risk",
            ]
        )
        for row in rows:
            ts = row.get("ts") or 0
            writer.writerow(
                [
                    datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds"),
                    ts,
                    row.get("device_id") or "",
                    row.get("lux"),
                    row.get("noise_db"),
                    row.get("temp_c"),
                    row.get("humidity"),
                    row.get("air_quality"),
                    row.get("distance_cm"),
                    bool(row.get("presence")),
                    bool(row.get("on_air")),
                    row.get("ready_score"),
                    row.get("health_score"),
                    row.get("fatigue_risk"),
                ]
            )
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="streamsense.csv"'},
        )

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        await hub.connect(websocket)
        try:
            await websocket.send_text(
                json.dumps(manager().current_state(), separators=(",", ":"), default=str)
            )
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            hub.disconnect(websocket)
        except Exception:
            hub.disconnect(websocket)

    return app


app = create_app()
