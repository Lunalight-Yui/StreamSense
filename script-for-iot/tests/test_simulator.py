from simulator.__main__ import Simulator


def test_simulator_normal_payload_shape():
    sim = Simulator("test-sim", fixed_scenario="normal")
    payload = sim.update(now=1000.0)
    assert payload["device_id"] == "test-sim"
    assert payload["simulated"] is True
    assert 0 <= payload["noise_db"] <= 140
    assert 0 <= payload["humidity"] <= 100
    assert 0 <= payload["air_quality"] <= 100
    assert payload["presence"] is True


def test_simulator_dark_and_absent_scenarios():
    sim = Simulator("test-sim", fixed_scenario="dark")
    payload = sim.update(now=1000.0)
    assert payload["presence"] is True
    assert payload["scenario"] == "dark"

    sim = Simulator("test-sim", fixed_scenario="absent")
    for i in range(8):
        payload = sim.update(now=1000.0 + i)
    assert payload["presence"] is False
    assert payload["distance_cm"] > 100


def test_lamp_control_raises_lux():
    sim = Simulator("test-sim", fixed_scenario="dark")
    first = sim.update(now=1000.0)
    sim.pwm = 100.0
    for i in range(8):
        last = sim.update(now=1001.0 + i)
    assert last["lux"] > first["lux"]
