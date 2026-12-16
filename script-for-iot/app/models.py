"""Model request/response dan payload sensor."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ActuatorState(BaseModel):
    light_pwm: float = Field(default=0, ge=0, le=100, description="PWM lampu 0-100")
    fan: bool = False
    buzzer: bool = False
    on_air_led: bool = False


class SensorReading(BaseModel):
    """Payload dari ESP32 / simulator.

    Semua sensor wajib ada supaya dashboard tidak menampilkan data setengah.
    """

    device_id: str = "streamsense-01"
    ts: float | None = Field(default=None, description="Unix epoch detik; opsional")
    lux: float = Field(ge=0, le=200000)
    noise_db: float = Field(ge=0, le=140)
    temp_c: float = Field(ge=-20, le=80)
    humidity: float = Field(ge=0, le=100)
    air_quality: float = Field(
        ge=0, le=100, description="Indeks relatif MQ-135, 0 bersih - 100 sangat buruk"
    )
    distance_cm: float = Field(ge=0, le=500)
    presence: bool = False
    simulated: bool = False
    firmware: str | None = None
    actuators: ActuatorState | None = None

    model_config = {"extra": "ignore"}


class OnAirRequest(BaseModel):
    active: bool
    source: str = "manual"


class ScenarioRequest(BaseModel):
    scenario: Literal[
        "auto",
        "normal",
        "dark",
        "bright",
        "noisy",
        "hot",
        "stuffy",
        "close",
        "absent",
        "live",
    ] = "auto"
    duration_sec: int = Field(default=45, ge=5, le=3600)


class SessionStopRequest(BaseModel):
    reason: str = "manual"


class Alert(BaseModel):
    id: str
    severity: Literal["info", "warning", "critical"]
    message: str
    hint: str = ""
    ts: float


class CheckItem(BaseModel):
    key: str
    label: str
    ok: bool
    status: Literal["ok", "warn", "bad", "unknown"]
    value: str
    hint: str = ""


class Scores(BaseModel):
    ready: int
    health: int
    fatigue_risk: int


class SessionInfo(BaseModel):
    active: bool
    started_at: float | None = None
    duration_sec: int = 0
    on_air: bool = False
    breaks: int = 0
    posture_alerts: int = 0
    noise_alerts: int = 0
    sitting_sec: int = 0


class StreamState(BaseModel):
    ts: float
    device_id: str | None = None
    sensors: dict[str, float | bool] | None = None
    actuators: ActuatorState = Field(default_factory=ActuatorState)
    scores: Scores = Field(default_factory=lambda: Scores(ready=0, health=0, fatigue_risk=0))
    checklist: list[CheckItem] = Field(default_factory=list)
    alerts: list[Alert] = Field(default_factory=list)
    session: SessionInfo = Field(default_factory=lambda: SessionInfo(active=False))
    on_air: bool = False
    on_air_source: str = "none"
    ready_to_live: bool = False
    simulated: bool = False
    mqtt_connected: bool = False
    obs_connected: bool = False
    ingest_source: str | None = None
    last_seen_sec_ago: float | None = None
    scenario: str = "auto"
    scenario_until: float | None = None
    server_version: str = "0.1.0"
