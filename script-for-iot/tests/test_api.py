from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    settings = Settings(
        db_path=tmp_path / "streamsense-test.db",
        mqtt_enabled=False,
        discord_enabled=False,
        obs_enabled=False,
        ml_model_path=tmp_path / "missing-model.joblib",
        max_history_points=240,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def payload(**overrides):
    data = {
        "device_id": "test-device",
        "lux": 520,
        "noise_db": 38,
        "temp_c": 24,
        "humidity": 50,
        "air_quality": 26,
        "distance_cm": 65,
        "presence": True,
        "simulated": True,
    }
    data.update(overrides)
    return data


def test_health(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["mqtt_enabled"] is False
    assert body["discord_enabled"] is False

    alias = client.get("/health")
    assert alias.status_code == 200
    assert alias.json()["ok"] is True


def test_ingest_state_and_history(client: TestClient):
    response = client.post("/api/ingest", json=payload())
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["scores"]["ready"] == 100

    state = client.get("/api/state").json()
    assert state["sensors"]["lux"] == 520
    assert state["ready_to_live"] is True
    assert state["session"]["active"] is True

    history = client.get("/api/history?minutes=15").json()
    assert history["count"] >= 1
    assert history["points"][0]["temp_c"] == 24


def test_ingest_validation(client: TestClient):
    response = client.post("/api/ingest", json=payload(lux=-1))
    assert response.status_code == 422


def test_alert_when_noisy(client: TestClient):
    client.post("/api/ingest", json=payload(noise_db=70))
    state = client.get("/api/state").json()
    assert state["ready_to_live"] is False
    assert any(alert["id"] == "noise" for alert in state["alerts"])
    assert state["scores"]["health"] < 100


def test_on_air_toggle_and_duplicate(client: TestClient):
    client.post("/api/ingest", json=payload())
    first = client.post("/api/onair", json={"active": True, "source": "manual"}).json()
    assert first["on_air"] is True
    second = client.post("/api/onair", json={"active": True, "source": "mqtt"}).json()
    assert second["on_air"] is True
    assert second["on_air_source"] == "manual"
    off = client.post("/api/onair", json={"active": False}).json()
    assert off["on_air"] is False


def test_break_and_stop_session(client: TestClient):
    client.post("/api/ingest", json=payload())
    broken = client.post("/api/session/break").json()
    assert broken["session"]["breaks"] == 1
    stopped = client.post("/api/session/stop", json={"reason": "test"}).json()
    assert stopped["ok"] is True
    assert stopped["summary"]["reason"] == "test"
    state = client.get("/api/state").json()
    assert state["session"]["active"] is False


def test_scenario_control(client: TestClient):
    response = client.post(
        "/api/demo/scenario", json={"scenario": "noisy", "duration_sec": 30}
    )
    assert response.status_code == 200
    assert response.json()["scenario"] == "noisy"
    assert client.get("/api/demo/scenario").json()["scenario"] == "noisy"
    reset = client.post("/api/demo/scenario", json={"scenario": "auto"})
    assert reset.json()["scenario"] == "auto"


def test_export_csv(client: TestClient):
    client.post("/api/ingest", json=payload())
    response = client.get("/api/export.csv?minutes=15")
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    lines = response.text.strip().splitlines()
    assert lines[0].startswith("timestamp,epoch,device_id")
    assert len(lines) >= 2


def test_sessions_endpoint(client: TestClient):
    client.post("/api/ingest", json=payload())
    client.post("/api/session/stop", json={"reason": "test"})
    sessions = client.get("/api/sessions").json()["sessions"]
    assert sessions
    assert sessions[0]["summary"]["reason"] == "test"
