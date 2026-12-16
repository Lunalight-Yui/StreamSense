import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
    load_dotenv(Path(__file__).resolve().parent / "script-for-iot" / ".env")
except ImportError:
    pass

import obsws_python as obs
import paho.mqtt.client as mqtt
import requests

BROKER = os.getenv("MQTT_BROKER", "broker.hivemq.com")
TOPIC = os.getenv("MQTT_ONAIR_TOPIC", "prefixunikmu/streamsense/onair")
WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL", "")
OBS_HOST = os.getenv("OBS_HOST", "localhost")
OBS_PORT = int(os.getenv("OBS_PORT", "4455"))
OBS_PASSWORD = os.getenv("OBS_PASSWORD", "")

m = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
m.connect(BROKER, 1883)
m.loop_start()


def on_stream_state_changed(data):
    live = data.output_active
    m.publish(TOPIC, "ON" if live else "OFF", retain=True)
    if WEBHOOK:
        requests.post(WEBHOOK, json={"content": "Live dimulai" if live else "Live selesai"}, timeout=10)


cl = obs.EventClient(host=OBS_HOST, port=OBS_PORT, password=OBS_PASSWORD)
cl.callback.register(on_stream_state_changed)
input("Tekan Enter untuk berhenti\n")
