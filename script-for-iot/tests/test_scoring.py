from app.scoring import evaluate, heuristic_fatigue


def _normal(**overrides):
    values = dict(
        lux=520,
        noise_db=38,
        temp_c=24,
        humidity=50,
        air_quality=26,
        distance_cm=65,
        presence=True,
        posture_alert_active=False,
        sitting_sec=60,
        break_interval_min=60,
    )
    values.update(overrides)
    return evaluate(**values)


def test_normal_room_is_ready():
    result = _normal()
    assert result["scores"]["ready"] == 100
    assert result["scores"]["health"] == 100
    assert result["ready_to_live"] is True
    assert all(item["status"] == "ok" for item in result["checklist"])


def test_dark_room_is_not_ready():
    result = _normal(lux=40)
    light = next(item for item in result["checklist"] if item["key"] == "light")
    assert light["status"] == "bad"
    assert result["ready_to_live"] is False
    assert any(alert["id"] == "light" for alert in result["alerts"])


def test_noisy_room_has_alert_and_lower_health():
    result = _normal(noise_db=68)
    noise = next(item for item in result["checklist"] if item["key"] == "noise")
    assert noise["status"] == "bad"
    assert result["scores"]["health"] < 100
    assert any(alert["id"] == "noise" for alert in result["alerts"])


def test_posture_alert_overrides_distance_status():
    result = _normal(distance_cm=32, posture_alert_active=True)
    posture = next(item for item in result["checklist"] if item["key"] == "posture")
    assert posture["status"] == "bad"
    assert result["ready_to_live"] is False
    assert any(alert["id"] == "posture" for alert in result["alerts"])


def test_absent_person_is_not_ready():
    result = _normal(presence=False, distance_cm=130)
    assert result["ready_to_live"] is False
    assert any(alert["id"] == "presence" for alert in result["alerts"])


def test_break_reminder_after_sitting_limit():
    result = _normal(sitting_sec=61 * 60)
    assert any(alert["id"] == "break" for alert in result["alerts"])


def test_fatigue_heuristic_increases_with_session():
    low = heuristic_fatigue(
        session_minutes=5, avg_noise=35, avg_temp=24, avg_air=25, posture_alerts=0, breaks=0
    )
    high = heuristic_fatigue(
        session_minutes=120, avg_noise=60, avg_temp=30, avg_air=80, posture_alerts=6, breaks=0
    )
    assert high > low
    assert 0 <= low <= 100
    assert 0 <= high <= 100
