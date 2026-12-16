# StreamSense

Studio cerdas untuk streamer, YouTuber, dan VTuber. Dashboard ini memantau enam
sensor, menghitung **Ready to Live**, memberi alert, mengontrol lampu/kipas/buzzer,
dan terhubung ke OBS serta Discord.

Status saat ini: **software + dashboard MVP sudah jalan** dan bisa didemokan
tanpa hardware memakai simulator.

## Fitur yang sudah ada

- Dashboard real-time lewat WebSocket.
- 6 sensor: BH1750 (lux), MAX4466 (noise), DHT22 (suhu + kelembapan),
  MQ-135 (kualitas udara relatif), HC-SR04 (jarak), PIR (kehadiran).
- Ready to Live check 7 item + skor 0-100.
- Skor kesehatan kreator, risiko kelelahan, timer duduk, pengingat istirahat.
- Alert otomatis untuk cahaya, noise, suhu, kelembapan, udara, postur, dan break.
- Kontrol aktuator lewat MQTT: PWM lampu, kipas, buzzer, LED ON AIR.
- Integrasi OBS WebSocket: ON AIR menyala saat stream/recording mulai.
- Notifikasi dan laporan sesi ke Discord webhook.
- Simulator dengan skenario normal, gelap, terang, berisik, panas, pengap,
  terlalu dekat, tidak ada orang, dan live.
- SQLite untuk history, event, sesi, dan export CSV.
- ML opsional untuk prediksi risiko kelelahan (sudah ada pipeline latih).

## Arsitektur

```text
ESP32 / simulator
      │  MQTT: sensors
      ▼
MQTT broker (HiveMQ publik / Mosquitto)
      │
      ▼
FastAPI server ── SQLite
      │  WebSocket
      ▼
Dashboard browser

FastAPI ── OBS WebSocket (stream/record -> ON AIR)
FastAPI ── Discord webhook (alert + laporan sesi)
FastAPI ── MQTT cmd (lampu, kipas, buzzer, LED ON AIR)
```

## Struktur

```text
script-for-iot/
├── app/
│   ├── main.py              # FastAPI, REST, WebSocket
│   ├── state.py             # sesi, skor, alert, aktuator
│   ├── scoring.py           # aturan ready/health/fatigue heuristic
│   ├── db.py                # SQLite
│   ├── mqtt_bridge.py       # subscribe sensor, publish command
│   ├── obs_bridge.py        # OBS WebSocket v5
│   ├── discord_notify.py    # webhook Discord
│   └── fatigue.py           # loader model ML
├── simulator/               # simulator ESP32 (HTTP / MQTT)
├── static/                  # dashboard (Chart.js lokal)
├── ml/                      # dataset sintetis + training
├── scripts/smoke.py         # smoke test server live
├── tests/                   # pytest
├── data/                    # database SQLite (gitignored)
├── .env                     # konfigurasi lokal (gitignored)
├── setup.sh
├── run.sh
├── demo.sh
└── simulate.sh
```

## Quick start

Dari WSL:

```bash
cd /home/Lylera/Downloads/iot/script-for-iot
./setup.sh
./demo.sh
```

Buka `http://127.0.0.1:8000` di browser Windows. `demo.sh` menjalankan server dan
simulator mode HTTP, lalu membersihkan keduanya saat Ctrl+C.

Kalau ingin menjalankan terpisah:

```bash
# terminal 1
./run.sh

# terminal 2
./simulate.sh --mode http --interval 2 --scenario auto
```

## Cara demo

1. Buka dashboard, biarkan simulator berjalan. Data dan grafik langsung bergerak.
2. Klik skenario **Gelap**, **Berisik**, **Panas**, **Pengap**, atau **Dekat**.
   Skenario aktif 45 detik, lalu kembali ke auto.
3. Lihat checklist dan alert berubah. PWM lampu akan menyesuaikan lux.
4. Klik **Mulai ON AIR** untuk simulasi lampu ON AIR dan event live.
5. Klik **Tes Discord** untuk memastikan webhook masuk.
6. Klik **Akhiri sesi** untuk melihat laporan sesi dan ringkasan di Discord.
7. Klik **Export CSV** untuk mengunduh data 60 menit terakhir.

## Konfigurasi

Semua konfigurasi ada di `.env`. File ini **jangan di-commit**.

| Variabel | Default | Keterangan |
|---|---|---|
| `PORT` | `8000` | Port dashboard |
| `DB_PATH` | `data/streamsense.db` | Lokasi SQLite |
| `MQTT_ENABLED` | `true` | Aktifkan bridge MQTT |
| `MQTT_BROKER` | `broker.hivemq.com` | Broker MQTT |
| `MQTT_TOPIC_PREFIX` | `prefixunikmu/streamsense` | Prefix topik; ganti dengan unik |
| `DISCORD_ENABLED` | `true` | Aktifkan webhook |
| `DISCORD_WEBHOOK_URL` | - | URL webhook Discord |
| `OBS_ENABLED` | `false` | Aktifkan OBS WebSocket |
| `OBS_HOST` | `127.0.0.1` | Host OBS |
| `OBS_PORT` | `4455` | Port OBS WebSocket |
| `OBS_PASSWORD` | - | Password OBS WebSocket |
| `BREAK_INTERVAL_MIN` | `60` | Pengingat istirahat |
| `POSTURE_HOLD_SEC` | `3` | Durasi dekat layar sebelum alert |
| `SESSION_END_GRACE_SEC` | `90` | Sesi berakhir setelah tidak ada orang |

### OBS

1. Buka OBS.
2. `Tools` -> `WebSocket Server Settings`.
3. Centang `Enable WebSocket server`.
4. Pastikan port `4455` dan isi password.
5. Set `OBS_ENABLED=true` dan `OBS_PASSWORD=...` di `.env`.
6. Restart server.

Saat OBS mulai streaming atau recording, dashboard mengirim ON AIR ke MQTT dan
menampilkan status live. Saat berhenti, ON AIR mati dan sesi bisa dikirim ke
Discord.

### Discord

Webhook sudah diisi di `.env` lokal. Klik **Tes Discord** di dashboard. Kalau
tidak ingin notifikasi saat development, set `DISCORD_ENABLED=false`.

## MQTT

Topik default mengikuti prefix di `.env`:

| Topik | Arah | Isi |
|---|---|---|
| `<prefix>/sensors` | ESP32 -> server | JSON sensor |
| `<prefix>/cmd` | server -> ESP32 | JSON perintah aktuator |
| `<prefix>/onair` | dua arah | `ON` / `OFF`, kompatibel dengan script OBS lama |
| `<prefix>/scenario` | server -> simulator | nama skenario |
| `<prefix>/state` | server -> perangkat | ringkasan state, retained |

Contoh payload sensor:

```json
{
  "device_id": "streamsense-01",
  "ts": 1796794000.0,
  "lux": 420.5,
  "noise_db": 38.2,
  "temp_c": 24.6,
  "humidity": 52.1,
  "air_quality": 31.0,
  "distance_cm": 62.0,
  "presence": true,
  "simulated": false,
  "firmware": "esp32-0.1"
}
```

Contoh perintah aktuator:

```json
{
  "light_pwm": 48.0,
  "fan": false,
  "buzzer": false,
  "on_air_led": false,
  "on_air": false,
  "ts": 1796794000.0
}
```

Catatan penting:

- `air_quality` adalah indeks relatif 0-100, bukan ppm. Semakin kecil semakin baik.
- `noise_db` dari MAX4466 juga relatif; kalibrasi dengan sound meter HP.
- MQTT HiveMQ publik bisa dipakai siapa saja. Ganti `MQTT_TOPIC_PREFIX` dengan
  sesuatu yang unik sebelum demo.
- Kalau broker lokal dipakai, install Mosquitto dan set `MQTT_BROKER=127.0.0.1`.

## Integrasi ESP32

Kontrak datanya sederhana: baca sensor, publish JSON ke `<prefix>/sensors` tiap
2 detik, dan subscribe `<prefix>/cmd` untuk aktuator. Firmware ESP32 tersedia
pada berkas `../fp_iot_mqtt.ino`.

Urutan yang disarankan:

1. Uji BH1750, DHT22, MQ-135, HC-SR04, PIR, MAX4466 satu per satu.
2. Gabungkan pembacaan dan kirim JSON ke MQTT.
3. Terapkan `light_pwm`, `fan`, `buzzer`, `on_air_led` dari `<prefix>/cmd`.
4. Baru sambungkan relay, MOSFET, dan LED strip.

Dashboard dan simulator sudah memakai kontrak ini, jadi firmware tinggal
menyesuaikan.

## REST API

| Method | Path | Fungsi |
|---|---|---|
| GET | `/api/health` | Status server, MQTT, OBS (alias: `/health`) |
| GET | `/api/state` | State terbaru |
| GET | `/api/history?minutes=15` | History untuk grafik |
| GET | `/api/events?limit=30` | Event terakhir |
| GET | `/api/sessions?limit=10` | Riwayat sesi |
| POST | `/api/ingest` | Kirim satu bacaan sensor |
| POST | `/api/onair` | `{ "active": true, "source": "manual" }` |
| POST | `/api/session/break` | Catat istirahat |
| POST | `/api/session/stop` | Akhiri sesi + summary |
| POST | `/api/demo/scenario` | `{ "scenario": "noisy", "duration_sec": 45 }` |
| GET | `/api/demo/scenario` | Skenario aktif |
| POST | `/api/test/discord` | Tes webhook |
| GET | `/api/export.csv?minutes=60` | Export CSV |
| WS | `/ws` | Stream state real-time |

## Machine learning

Lihat `ml/README.md`. Ringkasnya:

```bash
source .venv/bin/activate
pip install -r requirements-ml.txt
python -m ml.generate_dataset
python -m ml.train
```

Model disimpan di `ml/artifacts/fatigue_model.joblib` dan otomatis dipakai
setelah restart. Tanpa model, dashboard tetap jalan dengan heuristic.

## Testing

```bash
source .venv/bin/activate
python -m pytest -q

# server harus sedang berjalan
python scripts/smoke.py
python scripts/smoke.py --discord
```

21 test mencakup scoring, API, sesi, alert, export CSV, simulator, dan MQTT.
`scripts/smoke.py` menguji alur nyata terhadap server: ingest, alert, skenario,
istirahat, ON AIR, CSV, ringkasan sesi, dan (opsional) Discord.

## Troubleshooting

- **Port 8000 dipakai**: jalankan `PORT=8001 ./run.sh` lalu buka port 8001.
- **MQTT tidak connected**: cek internet/broker, atau set `MQTT_ENABLED=false`
  kalau hanya memakai simulator HTTP.
- **OBS tidak connected**: pastikan WebSocket server OBS aktif, password sama,
  dan `OBS_ENABLED=true`. Cek log server.
- **Discord tidak masuk**: klik Tes Discord, cek URL webhook, dan pastikan
  `DISCORD_ENABLED=true`.
- **Data tidak muncul**: pastikan simulator atau ESP32 mengirim ke
  `/api/ingest` atau topik `<prefix>/sensors`.
- **Grafik kosong**: Chart.js ada di `static/vendor/`; kalau file hilang,
  jalankan ulang download atau buka dashboard dengan internet lalu ganti ke CDN.

## Keamanan file

- `.env`, `data/*.db`, dan `ml/artifacts/*.joblib` sudah masuk `.gitignore`.
- Jangan commit webhook Discord, password OBS, atau database berisi data sesi.
- Ganti prefix MQTT publik sebelum demo.
- Ini proyek lokal; jangan expose port dashboard ke internet tanpa autentikasi.
