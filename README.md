# StreamSense

> Final Project Internet of Things (Kelas C - Kelompok 9), Departemen Teknologi Informasi, Institut Teknologi Sepuluh Nopember (ITS), Surabaya, 2026.
> Dibuat oleh: Yovi Prayudya Rizky Ramadhani (5027251107), Kaisar Hanif Pratama (5027241029), Ashkhabil Abror Budihardjo (5027251049), dan Daffa Ulhaq Fadhlurrahman (5027251033).

StreamSense adalah sistem studio cerdas berbasis Internet of Things (IoT) yang digabungkan dengan Machine Learning dan Computer Vision, lalu dihubungkan langsung ke **OBS Studio** melalui **OBS WebSocket**. Sistem ini memantau kondisi ruang rekaman maupun kondisi kreator secara langsung selama proses recording ataupun livestreaming berlangsung, sekaligus mengendalikan aktuator ruangan secara otomatis dan mengirim peringatan ke dashboard serta Discord.

## Apa saja yang ada di proyek ini

- Pemantauan 6 parameter ruangan dan ergonomi lewat ESP32 -> intensitas cahaya (`BH1750`), suhu dan kelembapan (`DHT22`), tingkat kebisingan relatif (`MAX4466`), kualitas udara relatif (`MQ-135`), jarak pengguna ke layar (`HC-SR04`), dan kehadiran pengguna (`PIR HC-SR501`).
- Kendali aktuator otomatis -> LED strip 12V berbasis PWM (MOSFET) untuk menjaga pencahayaan wajah, kipas mini 5V via relay dengan histeresis (nyala pada >= 28,0 °C dan mati pada <= 26,0 °C), buzzer peringatan postur (< 40 cm selama >= 3 detik), lampu indikator `ON AIR`, serta tampilan status lokal di OLED 0,96 inci I2C.
- Integrasi OBS WebSocket -> membaca status streaming dan recording di OBS Studio secara real-time, menyalakan indikator `ON AIR` (dengan jeda warm-up 5 detik), memulai atau menutup sesi pencatatan otomatis, serta mengambil cuplikan frame kamera OBS untuk analisis visi komputer.
- Machine Learning & Computer Vision -> model Random Forest untuk memprediksi risiko kelelahan kreator berdasarkan durasi duduk dan telemetri lingkungan, ditambah OpenCV + MediaPipe Face Landmarker (`boxes.py`) untuk mendeteksi mata tertutup/mengantuk (`EAR < 0,25`), wajah terlalu dekat ke kamera, serta kondisi frame terlalu gelap atau terlalu terang.
- Dashboard web real-time dan notifikasi -> dibangun dengan FastAPI, SQLite, MQTT, dan Chart.js untuk menampilkan skor *Ready to Live*, skor kesehatan ruangan, grafik historis, log alert, notifikasi serta ringkasan sesi ke Discord Webhook, dan pencatatan telemetri ke ThingSpeak.
- Mode simulator -> seluruh alur dashboard, skoring, ML, dan aktuator tetap bisa dijalankan serta diuji tanpa perangkat fisik ESP32.

## Arsitektur dan Tampilan Dashboard

![Arsitektur StreamSense](script-for-iot/docs/figures/architecture.png)

![Dashboard StreamSense](script-for-iot/docs/figures/dashboard.png)

## Struktur Repository

```text
StreamSense/
├── fp_iot_mqtt.ino             # Firmware ESP32 (sensor, aktuator, MQTT, OLED, Discord)
├── secrets.h.example           # Template kredensial Wi-Fi dan Discord untuk ESP32
├── boxes.py                    # Modul deteksi wajah, mata (EAR), dan kecerahan frame
├── script.py                   # Skrip ringan jembatan OBS WebSocket -> MQTT & Discord
├── fp-ideas.md                 # Dokumen ide awal dan konsep proyek StreamSense
└── script-for-iot/             # Server backend, dashboard web, ML, simulator, dan pengujian
    ├── app/                    # FastAPI, MQTT bridge, OBS bridge, vision, scoring, SQLite
    ├── ml/                     # Generator dataset sintetis, training Random Forest, dan model MediaPipe
    ├── simulator/              # Simulator perangkat ESP32 untuk uji skenario tanpa hardware
    ├── static/                 # Antarmuka dashboard web (HTML, CSS, JS, Chart.js)
    ├── tests/                  # Pengujian otomatis pytest (API, MQTT, scoring, simulator)
    ├── docs/figures/           # Diagram arsitektur, alur MQTT/sesi, skema DB, dan tangkapan layar
    ├── .env.example            # Template konfigurasi server, MQTT, OBS, dan Discord
    └── README.md               # Dokumentasi detail backend dan daftar endpoint API
```

## Hardware dan Peta Pin ESP32

| Komponen | Pin Modul | Pin ESP32 | Catatan |
|---|---|---|---|
| BH1750 (Cahaya) | SDA, SCL | GPIO 21, 22 | 3,3 V, alamat I2C `0x23` |
| OLED 0,96" SSD1306 | SDA, SCL | GPIO 21, 22 | 3,3 V, alamat I2C `0x3C` |
| DHT22 (Suhu & Kelembapan) | DATA (OUT) | GPIO 4 | 3,3 V |
| PIR HC-SR501 (Kehadiran) | OUT | GPIO 27 | 5 V |
| HC-SR04 (Jarak) | TRIG, ECHO | GPIO 5, GPIO 18 | 5 V; pin ECHO lewat pembagi tegangan 1k + 2k Ohm |
| MAX4466 (Kebisingan) | OUT | GPIO 34 | 3,3 V (ADC1) |
| MQ-135 (Kualitas Udara) | AO | GPIO 35 | 5 V; pin AO lewat pembagi tegangan 1k + 2k Ohm (ADC1) |
| Relay 2 Channel (Kipas 5V) | IN1 | GPIO 23 | 5 V, active LOW |
| Modul MOSFET (LED Strip 12V) | TRIG / PWM | GPIO 19 | Beban 12 V (step-down LM2596 untuk suplai 5 V) |
| Buzzer | + | GPIO 25 | Aktif (HIGH) |
| LED ON AIR | + (lewat 220 Ohm) | GPIO 26 | Indikator status live / recording |

## Cara Menjalankan

### 1. Server dan Dashboard (`script-for-iot`)

```bash
cd script-for-iot
cp .env.example .env
# Edit .env untuk mengisi MQTT_TOPIC_PREFIX, DISCORD_WEBHOOK_URL, dan OBS_PASSWORD jika dipakai
./setup.sh
./run.sh
```

Buka dashboard di `http://localhost:8000`. Untuk dokumentasi endpoint API dan opsi konfigurasi lengkap, lihat [script-for-iot/README.md](script-for-iot/README.md).

### 2. Menjalankan Mode Simulator (Tanpa Hardware)

```bash
cd script-for-iot
./demo.sh
# atau jalankan server dan simulator terpisah:
./run.sh
./simulate.sh
```

### 3. Melatih Model ML Risiko Kelelahan (Opsional)

```bash
cd script-for-iot
source .venv/bin/activate
pip install -r requirements-ml.txt
python -m ml.generate_dataset
python -m ml.train
```

### 4. Firmware ESP32 dan Koneksi OBS Studio

1. Salin `secrets.h.example` menjadi `secrets.h` di folder root yang sama dengan `fp_iot_mqtt.ino`, lalu isi SSID/password Wi-Fi (2,4 GHz) dan URL Discord Webhook.
2. Sesuaikan `MQTT_BROKER` dan prefix topik (`TOPIC_SENSORS`, `TOPIC_CMD`, `TOPIC_ONAIR`) di `fp_iot_mqtt.ino` agar sama dengan `MQTT_TOPIC_PREFIX` di `script-for-iot/.env`.
3. Upload `fp_iot_mqtt.ino` ke ESP32 menggunakan Arduino IDE.
4. Di OBS Studio, buka `Tools -> WebSocket Server Settings`, aktifkan WebSocket Server di port `4455`, lalu masukkan `OBS_ENABLED=true` dan `OBS_PASSWORD` yang sesuai ke `script-for-iot/.env`.

## Rencana Pengembangan Selanjutnya

Masih ada beberapa hal yang ingin disempurnakan untuk revisi berikutnya:

- Merapikan rangkaian ke PCB atau konektor solder supaya kabel sensor tidak mudah longgar saat perangkat dipindahkan.
- Pengujian kalibrasi fisik menyeluruh terhadap alat ukur acuan (termohigrometer, lux meter, sound level meter, dan meteran fisik).
- Melatih ulang model Random Forest menggunakan data sesi recording/livestreaming nyata menggantikan dataset sintetis awal.
- Penambahan kalibrasi otomatis baseline `MQ-135` setelah masa pemanasan sensor.

## Credit

Proyek ini dikerjakan bersama oleh **Kelompok 9 - Kelas C**, mata kuliah **Internet of Things**, Departemen Teknologi Informasi, Fakultas Teknologi Elektro dan Informatika Cerdas (FTEIC), Institut Teknologi Sepuluh Nopember (ITS):

| No | Nama | NRP |
|---|---|---|
| 1 | Yovi Prayudya Rizky Ramadhani | 5027251107 |
| 2 | Kaisar Hanif Pratama | 5027241029 |
| 3 | Ashkhabil Abror Budihardjo | 5027251049 |
| 4 | Daffa Ulhaq Fadhlurrahman | 5027251033 |

Terima kasih juga kepada Bapak **Ir. Muchammad Husni, M.Kom.** selaku dosen pengampu serta Departemen Teknologi Informasi ITS atas dukungan dan peminjaman peralatan praktikum.

Jika ada saran atau masukan untuk pengembangan proyek ini, silakan hubungi atau buat issue di repository ini.
