"""Vision check StreamSense: flags kotak + deteksi mata tertutup (EAR).

Sumber: boxes.py (kecerahan, grid, wajah, mata - jangan ditulis ulang) +
MediaPipe Face Landmarker (Tasks API) untuk Eye Aspect Ratio (EAR).

Kalibrasi EAR dari data-training (webcam 1280x720, kamar yang sama):
  mata terbuka  (correct-1/2/3/5/8) : 0.39 - 0.54
  mata tertutup (wrong-11/12)       : 0.06 - 0.19
  -> ambang 0.25 di tengah gap, tidak ada overlap

Aturan (dari tambahan.md):
  - warn hanya dikirim jika kondisi bertahan >= 3 detik berturut-turut
  - cooldown per flag supaya tidak spam
  - mata tertutup beberapa detik -> eyes_closed; lebih lama -> drowsy
  - kehadiran tetap dari sensor PIR (bukan kamera); face.found=False
    bukan berarti tidak ada orang

Model: ml/face_landmarker.task (download dari storage.googleapis.com
mediapipe-models, face_landmarker float16).
"""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

try:
    import cv2
    import numpy as np

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from boxes import analyze as boxes_analyze  # noqa: E402

    _CV_OK = True
except Exception as exc:  # pragma: no cover - tergantung environment
    _CV_OK = False
    log.warning("OpenCV/boxes tidak tersedia, vision check tidak aktif: %s", exc)

try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision

    _MP_OK = True
except Exception as exc:  # pragma: no cover
    _MP_OK = False
    log.warning("MediaPipe tidak terinstall, deteksi EAR tidak aktif: %s", exc)

# Indeks landmark Face Landmarker (478 titik, standar mediapipe).
EYE_LEFT = [33, 160, 158, 133, 153, 144]
EYE_RIGHT = [362, 385, 387, 263, 373, 380]

# EAR di bawah ini = mata tertutup (kalibrasi dari data-training).
EAR_CLOSED = 0.25

# Berapa lama mata harus tertutup sebelum flag eyes_closed aktif (detik).
HOLD_EYES_CLOSED_SEC = 3.0
# eyes_closed bertahan selama ini -> eskalasi jadi drowsy (detik).
DROWSY_AFTER_SEC = 6.0
# Hold umum untuk flag boxes (dark/overexposed/too_close).
HOLD_FLAG_SEC = 3.0
# Cooldown laporan per flag (detik) supaya tidak spam.
COOLDOWN_SEC = 60.0


def _ear(pts: list[tuple[float, float]]) -> float:
    """Eye Aspect Ratio dari 6 titik (2 horizontal, 4 vertikal)."""
    if len(pts) != 6:
        return -1.0
    p = np.array(pts)
    h = np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4])
    v = 2.0 * np.linalg.norm(p[0] - p[3])
    if v == 0:
        return -1.0
    return float(h / v)


class VisionChecker:
    """Cek kamera tiap frame; kumpulkan flag + laporan hold/cooldown.

    Dipakai dari thread kamera sendiri; hasil dibaca state manager.
    """

    def __init__(self, settings: Any) -> None:
        self.settings = settings
        self.enabled = bool(_CV_OK)
        self._landmarker: Any = None

        configured = getattr(settings, "vision_model_path", "") or ""
        if configured:
            model_path = Path(configured)
            if not model_path.is_absolute():
                model_path = Path(__file__).resolve().parent.parent / model_path
        else:
            model_path = Path(__file__).resolve().parent.parent / "ml" / "face_landmarker.task"
        if _MP_OK and _CV_OK and model_path.exists():
            try:
                # model_asset_buffer: model_asset_path kadang kena errno=12
                # (mmap gagal) di beberapa environment; lewat bytes lebih stabil.
                with open(model_path, "rb") as f:
                    model_buffer = f.read()
                options = mp_vision.FaceLandmarkerOptions(
                    base_options=mp_python.BaseOptions(model_asset_buffer=model_buffer),
                    num_faces=1,
                )
                self._landmarker = mp_vision.FaceLandmarker.create_from_options(options)
                log.info("Face landmarker dimuat dari %s", model_path)
            except Exception as exc:  # pragma: no cover
                log.warning("Face landmarker gagal dimuat: %s", exc)
        elif _MP_OK and _CV_OK:
            log.warning(
                "Model face landmarker tidak ada di %s, deteksi mata nonaktif "
                "(boxes flags tetap jalan).",
                model_path,
            )

        # flag -> sejak kapan kondisi ini bertahan
        self._held: dict[str, float] = {}
        # flag -> kapan terakhir dilaporkan (cooldown)
        self._reported: dict[str, float] = {}
        self._eyes_closed_since: float | None = None
        self.last_result: dict[str, Any] | None = None
        self.last_error: str | None = None

    @property
    def available(self) -> bool:
        return self.enabled

    # ------------------------------------------------------------------ core
    def process_frame(self, frame_bgr) -> dict[str, Any] | None:
        """Proses 1 frame; kembalikan dict flag yang AKTIF (sebelum hold)."""
        if not self.enabled:
            return None
        try:
            result = boxes_analyze(frame_bgr)
        except Exception as exc:
            self.last_error = f"analyze gagal: {exc}"
            return None

        flags: dict[str, bool] = dict(result.get("flags", {}))

        # EAR lewat Face Landmarker (kalau model tersedia)
        ear_avg = None
        if self._landmarker is not None:
            try:
                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                res = self._landmarker.detect(mp_img)
                if res.face_landmarks:
                    lm = res.face_landmarks[0]
                    left = _ear([(lm[i].x, lm[i].y) for i in EYE_LEFT])
                    right = _ear([(lm[i].x, lm[i].y) for i in EYE_RIGHT])
                    vals = [v for v in (left, right) if v >= 0]
                    if vals:
                        ear_avg = sum(vals) / len(vals)
            except Exception as exc:
                self.last_error = f"face landmarker gagal: {exc}"

        now = time.time()
        eyes_closed = ear_avg is not None and ear_avg < EAR_CLOSED
        if eyes_closed:
            if self._eyes_closed_since is None:
                self._eyes_closed_since = now
            closed_for = now - self._eyes_closed_since
            if closed_for >= HOLD_EYES_CLOSED_SEC:
                flags["eyes_closed"] = True
            if closed_for >= DROWSY_AFTER_SEC:
                flags["drowsy"] = True
        else:
            self._eyes_closed_since = None

        self.last_result = {
            "ts": now,
            "ear": round(ear_avg, 3) if ear_avg is not None else None,
            "flags": flags,
        }

        # Flag yang lolos hold >= HOLD_FLAG_SEC
        active: dict[str, bool] = {}
        for key, value in flags.items():
            if not value:
                self._held.pop(key, None)
                continue
            since = self._held.setdefault(key, now)
            if now - since >= HOLD_FLAG_SEC:
                active[key] = True
        self.active_flags = active
        return active

    def consume_reports(self) -> list[dict[str, Any]]:
        """Laporan untuk flag aktif yang lolos cooldown; tandai terkirim."""
        active = getattr(self, "active_flags", {})
        now = time.time()
        hints = {
            "dark": "Pencahayaan terlalu gelap untuk kamera; nyalakan lampu utama.",
            "overexposed": "Cahaya silau ke kamera; geser posisi/key light.",
            "too_close": "Terlalu dekat kamera/layar; mundur 50-90 cm.",
            "eyes_closed": "Mata tertutup beberapa detik; sepertinya mengantuk.",
            "drowsy": "Mata tertutup lama - risiko tidur saat streaming. Istirahat!",
        }
        severities = {
            "dark": "warning",
            "overexposed": "warning",
            "too_close": "warning",
            "eyes_closed": "warning",
            "drowsy": "critical",
        }
        out: list[dict[str, Any]] = []
        for key in active:
            last = self._reported.get(key, 0.0)
            if now - last < COOLDOWN_SEC:
                continue
            self._reported[key] = now
            ear = self.last_result.get("ear") if self.last_result else None
            message = f"Vision: {key}"
            if key in ("eyes_closed", "drowsy") and ear is not None:
                message = f"Vision: mata tertutup (EAR {ear:.2f})"
            out.append(
                {
                    "id": f"vision_{key}",
                    "severity": severities.get(key, "warning"),
                    "message": message,
                    "hint": hints.get(key, ""),
                    "ts": now,
                }
            )
        return out
