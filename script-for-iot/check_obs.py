"""
check_obs.py - diagnosa koneksi OBS, aman (password tidak pernah dicetak).

Taruh di folder script-for-iot/ (sejajar dengan .env), lalu:
    python check_obs.py
Buka OBS dulu, dan aktifkan Tools -> WebSocket Server Settings -> Enable WebSocket server.
"""
import base64
import sys

from app.config import Settings

cfg = Settings.from_env()
print("== Config terbaca ==")
print(f"OBS_ENABLED : {cfg.obs_enabled}   <- harus True, kalau False app sengaja tidak konek ke OBS")
print(f"OBS_HOST    : {cfg.obs_host}")
print(f"OBS_PORT    : {cfg.obs_port}")
print(f"OBS_PASSWORD: {'terisi (' + str(len(cfg.obs_password)) + ' karakter)' if cfg.obs_password else 'KOSONG'}")
if not cfg.obs_enabled:
    print("\n!! OBS_ENABLED=false di .env. Ubah jadi true lalu restart server.\n")

try:
    from obsws_python import ReqClient
except ImportError:
    sys.exit("obsws-python belum terpasang: pip install obsws-python")

print("== Koneksi ==")
try:
    req = ReqClient(host=cfg.obs_host, port=cfg.obs_port, password=cfg.obs_password or None, timeout=5)
except Exception as exc:
    print(f"GAGAL konek: {type(exc).__name__}: {exc}")
    print("Cek: OBS terbuka? WebSocket server aktif? Port & password sama dengan .env? Firewall?")
    sys.exit(1)

ver = req.get_version()
print(f"Terhubung. OBS {ver.obs_version}, obs-websocket {ver.obs_web_socket_version}")
print(f"Stream aktif: {req.get_stream_status().output_active} | Record aktif: {req.get_record_status().output_active}")

_r = req.get_current_program_scene()
scene = getattr(_r, "current_program_scene_name", None) or getattr(_r, "scene_name")
items = req.get_scene_item_list(scene).scene_items
print(f"Scene aktif : {scene}")
for it in items:
    print(f"  - {it['sourceName']}  (kind: {it.get('inputKind')})")
print("Video Capture Device (dshow_input) ada di scene aktif:", any(i.get("inputKind") == "dshow_input" for i in items))

print("== Screenshot ==")
shot = req.get_source_screenshot(scene, "png", 640, 360, -1)
data = shot.image_data.split(",", 1)[-1]
print(f"OK, ukuran PNG {len(base64.b64decode(data))} byte")