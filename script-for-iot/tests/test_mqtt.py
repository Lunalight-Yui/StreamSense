from dataclasses import dataclass

from app.config import Settings
from app.mqtt_bridge import MqttBridge, _parse_onair


@dataclass
class FakeMessage:
    topic: str
    payload: bytes
    retain: bool = False


def make_bridge(onair_calls: list[bool]) -> MqttBridge:
    settings = Settings(
        mqtt_enabled=False,
        mqtt_topic_prefix="test/streamsense",
        ml_model_path=Settings().ml_model_path,
    )
    return MqttBridge(settings, lambda payload: None, onair_calls.append)


def test_parse_onair_variants():
    assert _parse_onair("ON") is True
    assert _parse_onair("off") is False
    assert _parse_onair('{"active": true}') is True
    assert _parse_onair('{"on_air": false}') is False


def test_retained_onair_from_old_session_is_ignored():
    calls: list[bool] = []
    bridge = make_bridge(calls)

    bridge._on_message(
        None, None, FakeMessage(bridge.topic("onair"), b"ON", retain=True)
    )
    assert calls == []

    bridge._on_message(
        None, None, FakeMessage(bridge.topic("onair"), b"ON", retain=False)
    )
    assert calls == [True]

    bridge._on_message(
        None, None, FakeMessage(bridge.topic("onair"), b"OFF", retain=False)
    )
    assert calls == [True, False]
