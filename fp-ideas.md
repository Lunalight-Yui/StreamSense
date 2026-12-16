Ide project IoT 

# **Ide project IoT** 

Yovi Prayudya Rizky Ramadhani - 5027251107 - Class C 

# 🎬 **StreamSense** 

### **Studio Cerdas untuk Streamer, YouTuber, dan VTuber** 

**Tagline:** _Studio yang menjaga kualitas kontenmu dan kesehatanmu, otomatis._ 

Proyek ini dirancang **murah, ramah mahasiswa, dan bisa dikerjakan tim 2-4 orang dalam 6- 8 minggu** , serta bisa didemokan langsung di meja kamar. 

## **1. Ringkasan Ide** 

StreamSense adalah sistem IoT yang **memantau kondisi ruang rekaman** (cahaya, suara, suhu, udara, posisi duduk, kehadiran), lalu **menyesuaikan lingkungan secara otomatis** dan memberi peringatan agar konten tetap berkualitas dan kreator tetap sehat. Sistem juga terhubung dengan **OBS** , sehingga ada lampu **"ON AIR"** dan fitur **"Ready to Live" check** . 

## **2. Masalah Nyata** 

|**Masalah**|**Dampak**|
|---|---|
|Pencahayaan berubah<br>(siang/malam/mendung)|Wajah gelap atau terlalu terang, kualitas<br>video tidak konsisten|
|Noise tidak disadari (kipas, motor,<br>tetangga)|Audio jelek, penonton kabur, baru sadar<br>setelah diunggah|
|Ruangan panas dan pengap saat live<br>berjam-jam|Keringetan, pusing, konsentrasi turun|
|Duduk terlalu dekat layar dan lupa<br>istirahat|Mata lelah, postur buruk, risiko burnout|
|Lupa mengecek kondisi sebelum live|Live dimulai dengan setup berantakan|



## **3. Pemenuhan Kriteria Penilaian** 

1 / 7 

Ide project IoT 

|**Kriteria**|**Bagaimana StreamSense memenuhinya**|
|---|---|
|✅ **Bagus**|6 sensor, aktuator otomatis, integrasi OBS, dashboard, notifikasi,<br>arsitektur IoT lengkap|
|💡 **Kreatif**|Lampu ON AIR sinkron OBS, "Ready to Live" check, skor Kesehatan<br>Streamer, laporan sesi otomatis|
|🌱 **Bermanfaat**|Meningkatkan kualitas konten dan kesehatan kreator, relevan untuk<br>industri kreator yang terus tumbuh|
|🔌 **Minimal 4**<br>**sensor**|Terpenuhi:**6 sensor**|



## **4. Sensor (6 Buah)** 

|**No**|**Sensor**|**Fungsi**|**Perkiraan**<br>**Harga**|
|---|---|---|---|
|1|**BH1750**(cahaya,<br>digital I2C)|Ukur intensitas cahaya di area wajah, dasar<br>kontrol lampu otomatis|Rp15-25rb|
|2|**MAX4466**<br>(mikrofon analog)|Deteksi level noise ruangan|Rp25-40rb|
|3|**DHT22**|Suhu dan kelembapan ruangan|Rp35-60rb|
|4|**MQ-135**|Indikator kualitas udara (pengap/CO₂ relatif)|Rp25-45rb|
|5|**HC-SR04**<br>(ultrasonik)|Jarak pengguna ke layar (posture check)|Rp10-20rb|
|6|**PIR HC-SR501**|Deteksi kehadiran, memulai/menghentikan<br>timer sesi|Rp10-20rb|



- 💡 **Catatan untuk laporan:** MQ-135 dan MAX4466 menghasilkan nilai **relatif** (indikatif), bukan alat ukur presisi. Cukup dikalibrasi dengan baseline ruangan dan dibandingkan dengan alat ukur sederhana (misalnya aplikasi sound meter di HP). MQ-135 sebaiknya dipanaskan beberapa jam sebelum dipakai agar pembacaan stabil. 

## **5. Aktuator** 

|**Aktuator**|**Fungsi**|
|---|---|
|**LED strip / lampu LED + modul MOSFET**<br>**(PWM)**|Key light yang kecerahannya otomatis<br>menyesuaikan|
|**Lampu "ON AIR"**(LED merah / strip)|Menyala saat OBS sedang live|
|**Kipas mini via relay**|Menyala saat suhu tinggi|



2 / 7 

Ide project IoT 

**Aktuator Fungsi Buzzer + OLED 0.96" (opsional)** Alarm dan tampilan status di meja 

## **6. Arsitektur Sistem** 



<!-- Start of picture text -->
┌───────────────┐<br>6 Sensor ────────► │ ESP32 │ ────► Lampu, Kipas, ON AIR, Buzzer<br>└───────┬───────┘<br>│ WiFi / MQTT<br>┌───────▼───────┐<br>│ MQTT Broker │<br>└───┬───────┬───┘<br>│ │<br>┌───────────────▼─┐ ┌─▼───────────────────┐<br>│ Node-RED /      │ │ Script Python di PC │◄──► OBS (obs-<br>websocket)<br>│ Dashboard │ │ (jembatan OBS)      │<br>└───────┬─────────┘ └─────────────────────┘<br>│<br>Notifikasi Discord / Telegram<br><!-- End of picture text -->

|**Kebutuhan**|**Tools Gratis**|
|---|---|
|Pemrograman<br>ESP32|Arduino IDE / PlatformIO|
|Protokol|MQTT (HiveMQ public broker / Mosquitto)|
|Dashboard|Node-RED atau Blynk|
|Notifikasi|**Discord Webhook**(dekat dengan dunia kreator) atau Telegram Bot|
|Integrasi OBS|**obs-websocket**(sudah bawaan OBS versi terbaru) + Python<br>(<br>obsws-python)|



## **7.** 🔥 **Fitur Utama** 

### ✅ **Wajib (MVP)** 

1. **Auto Light Control:** BH1750 membaca cahaya, ESP32 mengatur PWM lampu agar pencahayaan wajah stabil (kontrol sederhana: _if terlalu gelap → naikkan, if terlalu terang_ 

3 / 7 

Ide project IoT 

_→ turunkan_ ). 

2. **Noise Monitor:** peringatan bila noise di atas ambang sebelum/selama rekaman. 

3. **Auto Fan:** kipas menyala otomatis saat suhu melewati batas. 

4. **Dashboard real-time:** semua sensor tampil dalam satu halaman. 

5. **Lampu ON AIR:** menyala otomatis saat OBS mulai streaming/recording. 

### 💡 **Nilai Tambah (Kreatif)** 

6. **"Ready to Live" Check** ✅ Sebelum live, sistem mengecek cahaya, noise, suhu, dan udara. Hasilnya: _"_ ✅ _Siap live!"_ atau _"_ ⚠ _Ruangan terlalu berisik dan cahaya kurang."_ 

7. **Skor Kesehatan Streamer (0-100):** gabungan suhu, udara, postur, dan durasi duduk, ditampilkan dengan warna hijau/kuning/merah. 

8. **Pengingat Istirahat & Postur:** timer mulai saat PIR mendeteksi kehadiran. Setiap 60 menit muncul pengingat istirahat (konsep 20-20-20 untuk mata), dan bila jarak ke layar < 40 cm muncul peringatan duduk terlalu dekat. 

9. **Laporan Sesi Otomatis:** setelah selesai live, kirim ringkasan ke Discord: durasi sesi, suhu rata-rata, momen noise tertinggi, jumlah peringatan postur, dan skor kesehatan. 

### 🚀 **Opsional (cukup disebut sebagai pengembangan lanjutan)** 

Integrasi chat penonton memicu efek lampu 

Model ML untuk memprediksi kapan kreator mulai kelelahan 

Aplikasi mobile khusus 

## **8. Alur Kerja Sistem** 

PIR mendeteksi orang ──► Timer sesi mulai │ ▼ Sensor dibaca tiap beberapa detik │ ├─► Cahaya kurang?   ──► Lampu dinaikkan (PWM) ├─► Suhu tinggi?     ──► Kipas ON ├─► Noise tinggi?    ──► Notifikasi + indikator merah ├─► Terlalu dekat?   ──► Buzzer / notif postur └─► Udara pengap?    ──► Pengingat buka jendela 

OBS mulai live ──► Lampu ON AIR menyala Selesai live ──► Laporan sesi dikirim ke Discord 

4 / 7 

Ide project IoT 

## **9. Estimasi Biaya (Perkiraan)** 

|**Komponen**|**Estimasi**|
|---|---|
|ESP32|Rp60-80rb|
|6 sensor (BH1750, MAX4466, DHT22, MQ-135, HC-SR04, PIR)|Rp120-210rb|
|Relay 2 channel|Rp15-25rb|
|LED strip + modul MOSFET + adaptor 12V|Rp90-150rb|
|Kipas mini|Rp20-40rb|
|Buzzer, LED ON AIR, OLED (opsional)|Rp20-60rb|
|Breadboard, kabel, casing|Rp50-100rb|
|**Total**|**± Rp400rb - Rp700rb**|



_Harga bisa berbeda tergantung toko/marketplace._ 

## **10. Timeline 8 Minggu** 

|**Minggu**|**Target**|
|---|---|
|1|Finalisasi ide, beli komponen, belajar dasar ESP32 + MQTT|
|2|Uji tiap sensor satu per satu, kalibrasi baseline|
|3|Gabungkan semua sensor di ESP32, kirim data ke MQTT|
|4|Dashboard Node-RED + notifikasi Discord|
|5|Aktuator: kontrol lampu PWM, kipas, buzzer|
|6|Integrasi OBS (lampu ON AIR) + fitur "Ready to Live"|
|7|Skor kesehatan, pengingat istirahat, laporan sesi, pengujian end-to-end|
|8|Dokumentasi, video demo, presentasi|



## **11. Pembagian Peran (Contoh Tim 4)** 

|**Peran**|**Tugas**|
|---|---|
|Hardware|Rangkaian, sensor, kalibrasi, casing|
|Firmware|Kode ESP32, kontrol lampu dan kipas|
|Software/Cloud|MQTT, Node-RED, Discord bot, integrasi OBS|
|Dokumentasi & UX|Desain dashboard, pengujian, laporan, video demo|



5 / 7 

Ide project IoT 

## **12. Rencana Pengujian (Untuk Laporan & Demo)** 

|**Pengujian**|**Cara**|
|---|---|
|Akurasi<br>suhu/kelembapan|Bandingkan dengan termometer/hygrometer|
|Akurasi cahaya|Bandingkan dengan aplikasi lux meter di HP|
|Level noise|Bandingkan tren dengan aplikasi sound meter|
|Kestabilan pencahayaan|Ukur lux wajah saat tirai dibuka/ditutup, dengan dan tanpa<br>StreamSense|
|Waktu respons|Dari OBS mulai live sampai lampu ON AIR menyala|
|Postur|Dekatkan badan ke layar, ukur jarak dan waktu muncul<br>peringatan|



#### **Skenario demo yang menarik:** 

1. Matikan lampu ruangan → lampu StreamSense otomatis naik 

2. Buat suara berisik → peringatan muncul di dashboard dan Discord 

3. Klik "Start Streaming" di OBS → lampu ON AIR menyala 

4. Dekatkan wajah ke layar → buzzer berbunyi 

5. Akhiri live → laporan sesi muncul di Discord 

## **13. Manfaat & Dampak** 

**Kualitas konten:** pencahayaan dan audio lebih konsisten 

- **Kesehatan:** mengurangi risiko mata lelah, postur buruk, dan kelelahan 

- **Produktivitas:** persiapan live lebih cepat dengan checklist otomatis 

- **Edukasi:** menggabungkan IoT, integrasi software, dan pengolahan data dalam satu proyek 

**Relevan:** bisa dipakai YouTuber, streamer, VTuber, bahkan pelajar yang belajar online 

## **14. Batasan & Pengembangan Lanjutan** 

**Batasan:** sensor murah bersifat indikatif, kontrol cahaya sederhana, pengujian dilakukan di satu ruangan. 

**Pengembangan:** kontrol lampu lebih canggih (PID), sensor CO₂ asli (MH-Z19), integrasi chat penonton, aplikasi mobile, dan model ML untuk prediksi kelelahan. 

6 / 7 

Ide project IoT 

## **15. Poin Jual untuk Presentasi** 

_"StreamSense mengubah meja rekaman biasa menjadi studio cerdas yang menjaga kualitas konten dan kesehatan kreator, dengan biaya di bawah Rp700 ribu dan dibuat dari komponen yang mudah didapat."_ 

7 / 7 

