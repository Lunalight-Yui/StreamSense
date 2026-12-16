"""Prediksi risiko kelelahan.

Kalau model hasil training ada di ml/artifacts/fatigue_model.joblib, model itu
dipakai. Kalau belum ada, aplikasi tetap jalan memakai heuristic.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .scoring import heuristic_fatigue

log = logging.getLogger(__name__)

FEATURES = [
    "session_minutes",
    "avg_temp",
    "avg_humidity",
    "avg_air",
    "avg_noise",
    "posture_alerts",
    "breaks",
]


class FatigueModel:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._model: Any = None
        self._features: list[str] = list(FEATURES)
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            log.info("Model fatigue belum ada di %s, memakai heuristic.", self.path)
            return
        try:
            import joblib

            loaded = joblib.load(self.path)
            if isinstance(loaded, dict):
                self._model = loaded.get("model")
                self._features = list(loaded.get("features") or FEATURES)
            else:
                self._model = loaded
            if self._model is None:
                raise ValueError("artifact tidak berisi model")
            log.info("Model fatigue dimuat dari %s", self.path)
        except Exception as exc:  # pragma: no cover - tergantung environment
            log.warning("Gagal memuat model fatigue: %s", exc)
            self._model = None

    @property
    def available(self) -> bool:
        return self._model is not None

    def predict(
        self,
        *,
        session_minutes: float,
        avg_temp: float,
        avg_humidity: float,
        avg_air: float,
        avg_noise: float,
        posture_alerts: int,
        breaks: int,
    ) -> int:
        if self._model is None:
            return heuristic_fatigue(
                session_minutes=session_minutes,
                avg_noise=avg_noise,
                avg_temp=avg_temp,
                avg_air=avg_air,
                posture_alerts=posture_alerts,
                breaks=breaks,
            )
        try:
            value_map = {
                "session_minutes": session_minutes,
                "avg_temp": avg_temp,
                "avg_humidity": avg_humidity,
                "avg_air": avg_air,
                "avg_noise": avg_noise,
                "posture_alerts": posture_alerts,
                "breaks": breaks,
            }
            values = [value_map[name] for name in self._features]
            pred = self._model.predict([values])[0]
            return int(round(max(0.0, min(100.0, float(pred)))))
        except Exception as exc:  # pragma: no cover
            log.warning("Prediksi model gagal: %s", exc)
            return heuristic_fatigue(
                session_minutes=session_minutes,
                avg_noise=avg_noise,
                avg_temp=avg_temp,
                avg_air=avg_air,
                posture_alerts=posture_alerts,
                breaks=breaks,
            )
