/*
  StreamSense - Sensor + Aktuator + MQTT + Discord Alert (ESP32)
  ---------------------------------------------------------------
  Sensor   : BH1750, DHT22/DHT11 (auto-detect), PIR HC-SR501,
             HC-SR04, MAX4466, MQ-135
  Display  : OLED 0.96" I2C (0x3C)
  Aktuator : Relay IN1 (Mini Fan 5V), MOSFET XY-MOS (LED Strip 12V),
             Buzzer, LED ON AIR
  Output   : Serial Monitor (115200 baud) + OLED + MQTT + Discord

  Perubahan dari versi sebelumnya:
    - Semua sensor dicetak tiap detik (bukan cuma error DHT)
    - DHT22/DHT11 auto-detect (coba DHT22 dulu, fallback DHT11)
    - Error DHT dikirim ke Discord webhook (anti-spam: tiap 10 menit,
      dan butuh 3x gagal berturut-turut; ada notif pulih)
    - WiFi multi-network (coba hotspot lalu WiFi kampus)
    - MQTT reconnect non-blocking

  Perintah di Serial Monitor (ketik 1 huruf lalu Enter):
    f = Toggle Mini Fan (Relay GPIO 23) ON/OFF
    l = Ubah terang LED Strip 12V (MOSFET GPIO 19): 0% -> 25% -> 50% -> 100%
    o = Toggle LED ON AIR (GPIO 26) ON/OFF
    b = Tes bunyi Buzzer (GPIO 25)
    t = Auto-tes semua aktuator berurutan
    i = Scan alamat I2C (cek BH1750 0x23 & OLED 0x3C)

  PETA PIN
    BH1750     : SDA = 21, SCL = 22   (3.3V, addr 0x23)
    OLED 0.96" : SDA = 21, SCK = 22   (3.3V, addr 0x3C)
    DHT22      : DATA = 4             (3.3V, pull-up 10k ke 3.3V)
    PIR        : OUT = 27             (5V)
    HC-SR04    : TRIG = 5, ECHO = 18  (5V, ECHO lewat pembagi 1k + 2k)
    MAX4466    : OUT = 34             (3.3V)
    MQ-135     : AO = 35              (5V, AO lewat pembagi 1k + 2k)
    Relay IN1  : IN1 = 23             (5V, active LOW)
    MOSFET     : TRIG/PWM = 19        (12V load)
    Buzzer     : + = 25
    LED ON AIR : + = 26               (lewat resistor 220 ohm)
*/

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <BH1750.h>
#include <DHT.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ---------- Pin Sensor ----------
#define PIN_SDA       21
#define PIN_SCL       22
#define PIN_DHT        4
#define PIN_PIR       27
#define PIN_TRIG       5
#define PIN_ECHO      18
#define PIN_MIC       34
#define PIN_MQ        35

// ---------- Pin Aktuator ----------
#define PIN_RELAY     23   // Relay IN1 -> Mini Fan 5V (HL-52S active LOW)
#define PIN_MOSFET    19   // XY-MOS TRIG/PWM -> LED Strip 12V
#define PIN_BUZZER    25   // Buzzer
#define PIN_LED_ONAIR 26   // LED ON AIR (lewat resistor 220 ohm)

// ---------- Konfigurasi OLED ----------
#define SCREEN_WIDTH  128
#define SCREEN_HEIGHT 64
#define OLED_RESET     -1
#define OLED_ADDR     0x3C

// Ubah ke false jika relay kamu ternyata active HIGH
const bool RELAY_ACTIVE_LOW = true;

// ---------- Konfigurasi WiFi (ESP32 hanya 2.4 GHz) ----------
struct WifiCred {
  const char* ssid;
  const char* pass;
};

// Salin secrets.h.example menjadi secrets.h untuk mengisi kredensial lokal
#if __has_include("secrets.h")
  #include "secrets.h"
#else
  #define WIFI_SSID_1 "YOUR_WIFI_SSID_1"
  #define WIFI_PASS_1 "YOUR_WIFI_PASSWORD_1"
  #define WIFI_SSID_2 "YOUR_WIFI_SSID_2"
  #define WIFI_PASS_2 "YOUR_WIFI_PASSWORD_2"
  #define DISCORD_WEBHOOK_URL "https://discord.com/api/webhooks/YOUR_WEBHOOK_ID/YOUR_WEBHOOK_TOKEN"
#endif

const WifiCred WIFI_LIST[] = {
  { WIFI_SSID_1, WIFI_PASS_1 },
  { WIFI_SSID_2, WIFI_PASS_2 },
};
const size_t WIFI_COUNT = sizeof(WIFI_LIST) / sizeof(WIFI_LIST[0]);

// ---------- Konfigurasi MQTT ----------
const char* MQTT_BROKER   = "mqtt-dashboard.com";
const int   MQTT_PORT     = 1883;
const char* MQTT_CLIENT   = "streamsense-esp32-01";
const char* TOPIC_SENSORS = "Yuii/streamsense/sensors";
const char* TOPIC_CMD     = "Yuii/streamsense/cmd";
const char* TOPIC_ONAIR   = "Yuii/streamsense/onair";

// ---------- Konfigurasi Discord ----------
const char* DISCORD_WEBHOOK = DISCORD_WEBHOOK_URL;

// ---------- Objek ----------
BH1750 lightMeter;
DHT dht22(PIN_DHT, DHT22);
DHT dht11(PIN_DHT, DHT11);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// ---------- Status ----------
bool bh1750Ok = false;
bool oledOk   = false;
bool mqttOk   = false;

bool fanOn    = false;
bool onAirOn  = false;
int  ledStep  = 0;  // 0=0%, 1=25%, 2=50%, 3=100%
const int LED_DUTY[4] = {0, 64, 128, 255};

// ---------- DHT (auto-detect tipe) ----------
float lastTemp = NAN;
float lastHum  = NAN;
unsigned long lastDhtRead = 0;
const unsigned long DHT_INTERVAL = 2500;

bool dhtUse22 = true;        // mulai dengan DHT22 (sesuai modul)
bool dhtLocked = false;      // true kalau tipe sudah ketemu
unsigned long lastDhtSwitch = 0;
int dhtFailStreak = 0;

// ---------- Timing ----------
unsigned long lastPrint = 0;
const unsigned long PRINT_INTERVAL = 1000;

unsigned long lastPublish = 0;
const unsigned long PUBLISH_INTERVAL = 2000;

unsigned long lastReconnect = 0;
unsigned long lastWifiRetry = 0;

// ---------- Helper Aktuator ----------
void setFan(bool on) {
  fanOn = on;
  if (RELAY_ACTIVE_LOW) {
    digitalWrite(PIN_RELAY, on ? LOW : HIGH);
  } else {
    digitalWrite(PIN_RELAY, on ? HIGH : LOW);
  }
}

void setLedStripStep(int step) {
  ledStep = step % 4;
  analogWrite(PIN_MOSFET, LED_DUTY[ledStep]);
}

void setOnAir(bool on) {
  onAirOn = on;
  digitalWrite(PIN_LED_ONAIR, on ? HIGH : LOW);
}

void beepBuzzer(int durationMs = 200) {
  digitalWrite(PIN_BUZZER, HIGH);
  delay(durationMs);
  digitalWrite(PIN_BUZZER, LOW);
}

// ---------- Scanner I2C ----------
void scanI2C() {
  Serial.println("--- Scan I2C (SDA=21, SCL=22) ---");
  int found = 0;
  for (byte addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.print("  Ditemukan: 0x");
      if (addr < 16) Serial.print("0");
      Serial.print(addr, HEX);
      if (addr == 0x23 || addr == 0x5C) Serial.print("  (BH1750)");
      if (addr == 0x3C || addr == 0x3D) Serial.print("  (OLED)");
      Serial.println();
      found++;
    }
  }
  if (found == 0) Serial.println("  Tidak ada perangkat I2C terdeteksi!");
  Serial.println("---------------------------------");
}

// ---------- Fungsi Baca Sensor ----------
float readDistanceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 30000UL);
  if (duration == 0) return -1;
  return duration * 0.0343f / 2.0f;
}

int readNoiseLevel() {
  const unsigned long windowMs = 50;
  unsigned long start = millis();
  int sigMin = 4095;
  int sigMax = 0;
  while (millis() - start < windowMs) {
    int v = analogRead(PIN_MIC);
    if (v < sigMin) sigMin = v;
    if (v > sigMax) sigMax = v;
  }
  return sigMax - sigMin;
}

int readAirQualityRaw() {
  long sum = 0;
  for (int i = 0; i < 10; i++) {
    sum += analogRead(PIN_MQ);
    delay(2);
  }
  return sum / 10;
}

// ---------- Discord Webhook ----------
bool sendDiscord(const String& content) {
  if (WiFi.status() != WL_CONNECTED) return false;

  WiFiClientSecure client;
  client.setInsecure();  // tidak perlu verifikasi CA untuk webhook

  HTTPClient https;
  https.setConnectTimeout(8000);
  https.setTimeout(8000);
  if (!https.begin(client, DISCORD_WEBHOOK)) return false;

  https.addHeader("Content-Type", "application/json");
  String body = "{\"content\":\"" + content + "\"}";
  int code = https.POST(body);
  https.end();

  Serial.printf("Discord: HTTP %d\n", code);
  return code >= 200 && code < 300;
}

void sendDhtAlert(bool ok) {
  static bool alerted = false;
  static unsigned long lastAttempt = 0;
  static unsigned long lastAlertAt = 0;

  const unsigned long RETRY_MS   = 60000UL;        // 1 menit antar percobaan
  const unsigned long REALERT_MS = 10UL * 60000UL; // ulangi alert tiap 10 menit

  if (ok) {
    if (alerted && millis() - lastAttempt >= RETRY_MS) {
      lastAttempt = millis();
      if (sendDiscord("**StreamSense** :white_check_mark: DHT pulih, suhu & kelembapan kembali terbaca.")) {
        alerted = false;
        Serial.println("Discord: notif DHT pulih terkirim");
      }
    }
    return;
  }

  if (dhtFailStreak < 3) return;  // butuh 3x gagal berturut-turut

  bool needAlert = (!alerted) || (millis() - lastAlertAt >= REALERT_MS);
  if (!needAlert) return;
  if (millis() - lastAttempt < RETRY_MS) return;
  lastAttempt = millis();

  char msg[240];
  snprintf(msg, sizeof(msg),
           "**StreamSense** :warning: **DHT gagal dibaca** (gagal %d kali berturut-turut). "
           "Cek wiring DATA GPIO4 / VCC 3.3V / pull-up 10k, atau tipe sensor (DHT11 vs DHT22).",
           dhtFailStreak);

  if (sendDiscord(String(msg))) {
    alerted = true;
    lastAlertAt = millis();
    Serial.println("Discord: alert DHT terkirim");
  } else {
    Serial.println("Discord: gagal kirim alert (WiFi belum connect?)");
  }
}

// ---------- DHT Auto-detect ----------
void dhtUpdate() {
  DHT& d = dhtUse22 ? dht22 : dht11;
  lastTemp = d.readTemperature();
  lastHum  = d.readHumidity();
  bool ok  = !isnan(lastTemp) && !isnan(lastHum);

  if (ok) {
    dhtFailStreak = 0;
    if (!dhtLocked) {
      dhtLocked = true;
      Serial.printf("DHT: terbaca sebagai %s\n", dhtUse22 ? "DHT22" : "DHT11");
    }
    sendDhtAlert(true);
  } else {
    if (dhtFailStreak < 100000) dhtFailStreak++;

    // Kalau tipe belum ketemu, coba tukar DHT22 <-> DHT11 tiap 5 detik
    if (!dhtLocked && millis() - lastDhtSwitch > 5000) {
      lastDhtSwitch = millis();
      dhtUse22 = !dhtUse22;
      if (dhtUse22) dht22.begin(); else dht11.begin();
      Serial.printf("DHT: belum terbaca, coba tipe %s\n", dhtUse22 ? "DHT22" : "DHT11");
    }
    sendDhtAlert(false);
  }
}

// ---------- Update Tampilan OLED ----------
void updateOLED(float lux, float temp, float hum, int pir, float dist, int noise, int mqRaw) {
  if (!oledOk) return;

  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);

  display.print("StreamSense ");
  display.println(onAirOn ? "[ON AIR]" : "[TEST]");

  display.print("T:");
  if (isnan(temp)) display.print("ERR");
  else display.print(temp, 1);
  display.print("C H:");
  if (isnan(hum)) display.print("ERR");
  else display.print(hum, 0);
  display.println("%");

  display.print("Lux:");
  if (bh1750Ok && lux >= 0) display.print(lux, 0);
  else display.print("ERR");
  display.print(" Dist:");
  if (dist < 0) display.println("--");
  else { display.print(dist, 0); display.println("cm"); }

  display.print("PIR:");
  display.print(pir ? "GERAK" : "DIAM ");
  display.print(" Mic:");
  display.println(noise);

  display.print("MQ :");
  display.println(mqRaw);

  display.print("Fan:");
  display.print(fanOn ? "ON " : "OFF");
  display.print(" LED:");
  display.print((LED_DUTY[ledStep] * 100) / 255);
  display.println("%");

  display.display();
}

// ---------- Auto-Tes Semua Aktuator ----------
void runActuatorSelfTest() {
  Serial.println("\n=== MULAI AUTO-TES AKTUATOR ===");

  Serial.println("1. LED ON AIR -> NYALA 1 detik");
  setOnAir(true);
  delay(1000);
  setOnAir(false);

  Serial.println("2. Buzzer -> BEEP 2x");
  beepBuzzer(150);
  delay(150);
  beepBuzzer(150);

  Serial.println("3. Relay Mini Fan -> NYALA 2 detik");
  setFan(true);
  delay(2000);
  setFan(false);

  Serial.println("4. MOSFET LED Strip -> Fade 0% -> 100% -> 0%");
  for (int d = 0; d <= 255; d += 15) {
    analogWrite(PIN_MOSFET, d);
    delay(60);
  }
  for (int d = 255; d >= 0; d -= 15) {
    analogWrite(PIN_MOSFET, d);
    delay(60);
  }
  setLedStripStep(0);

  Serial.println("=== AUTO-TES SELESAI ===\n");
}

// ---------- Baca Perintah Serial Monitor ----------
void handleSerialCommands() {
  while (Serial.available()) {
    char c = tolower(Serial.read());
    if (c == '\n' || c == '\r' || c == ' ') continue;

    if (c == 'f') {
      setFan(!fanOn);
      Serial.print(">> Mini Fan (Relay): ");
      Serial.println(fanOn ? "ON" : "OFF");
    } else if (c == 'l') {
      setLedStripStep(ledStep + 1);
      Serial.print(">> LED Strip PWM: ");
      Serial.print((LED_DUTY[ledStep] * 100) / 255);
      Serial.println("%");
    } else if (c == 'o') {
      setOnAir(!onAirOn);
      Serial.print(">> LED ON AIR: ");
      Serial.println(onAirOn ? "ON" : "OFF");
    } else if (c == 'b') {
      Serial.println(">> Buzzer BEEP");
      beepBuzzer(200);
    } else if (c == 't') {
      runActuatorSelfTest();
    } else if (c == 'i') {
      scanI2C();
    }
  }
}

// ---------- MQTT ----------
void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String t = String(topic);
  String msg;
  for (unsigned int i = 0; i < length; i++) msg += (char)payload[i];

  Serial.print("MQTT masuk [");
  Serial.print(topic);
  Serial.print("]: ");
  Serial.println(msg);

  if (t == String(TOPIC_CMD)) {
    // {"light_pwm":0-100,"fan":true,"buzzer":true,"on_air_led":true}
    StaticJsonDocument<256> doc;
    if (deserializeJson(doc, msg) == DeserializationError::Ok) {
      // LED strip: terima 0-100 lalu konversi ke PWM 8 bit
      if (!doc["light_pwm"].isNull()) {
        float pwm = doc["light_pwm"].as<float>();
        if      (pwm <= 0)   setLedStripStep(0);
        else if (pwm <= 25)  setLedStripStep(1);
        else if (pwm <= 60)  setLedStripStep(2);
        else                 setLedStripStep(3);
      }
      if (!doc["fan"].isNull())        setFan(doc["fan"].as<bool>());
      if (!doc["on_air_led"].isNull()) setOnAir(doc["on_air_led"].as<bool>());
      // Buzzer dipakai server sebagai alarm postur: bunyi 1x per pesan
      if (doc["buzzer"] == true) beepBuzzer(200);
    } else {
      Serial.println("  (payload cmd bukan JSON valid)");
    }
  } else if (t == String(TOPIC_ONAIR)) {
    // kompatibilitas script OBS lama: "ON"/"OFF"
    String v = msg;
    v.trim();
    v.toUpperCase();
    setOnAir(v == "ON" || v == "1" || v == "TRUE");
  }
}

void ensureMqtt() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;

  Serial.print("MQTT connecting...");
  if (mqtt.connect(MQTT_CLIENT)) {
    mqttOk = true;
    mqtt.subscribe(TOPIC_CMD);
    mqtt.subscribe(TOPIC_ONAIR);
    Serial.println(" terhubung (subscribe cmd + onair)");
  } else {
    Serial.printf(" gagal (state=%d)\n", mqtt.state());
  }
}

// ---------- WiFi ----------
void connectWiFi() {
  Serial.println("WiFi: mencari jaringan 2.4 GHz...");
  for (size_t i = 0; i < WIFI_COUNT; i++) {
    Serial.printf("  - mencoba \"%s\"", WIFI_LIST[i].ssid);
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_LIST[i].ssid, WIFI_LIST[i].pass);

    unsigned long start = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - start < 10000) {
      delay(300);
      Serial.print(".");
    }

    if (WiFi.status() == WL_CONNECTED) {
      Serial.printf("\nWiFi OK: %s  IP: %s\n",
                    WIFI_LIST[i].ssid, WiFi.localIP().toString().c_str());
      return;
    }

    WiFi.disconnect(true);
    Serial.println(" gagal");
  }
  Serial.println("WiFi: tidak ada yang tersambung (ESP32 hanya bisa 2.4 GHz;"
                 " pastikan hotspot/WiFi di band 2.4 GHz).");
}

// ---------- Publish Sensor ----------
void publishSensors(float lux, float temp, float hum, int pir, float dist, int noise, int mqRaw) {
  if (!mqtt.connected()) return;

  // Konversi mentah -> satuan yang dipakai server StreamSense
  float tempC   = isnan(temp) ? 25.0 : temp;
  float humPct  = isnan(hum)  ? 50.0 : hum;
  float distCm  = dist < 0 ? 0.0 : dist;

  // Noise relatif (0-4095) -> perkiraan dB (kasar, MAX4466 tanpa kalibrasi)
  float noiseDb = min(140.0f, noise * 0.04f);

  // MQ-135 raw (0-4095) -> indeks relatif 0-100 seperti simulator
  float airIdx  = min(100.0f, (mqRaw / 4095.0f) * 100.0f);

  StaticJsonDocument<256> doc;
  doc["device_id"]    = "streamsense-01";
  doc["ts"]           = (uint32_t)(millis() / 1000);
  doc["lux"]          = isnan(lux) || lux < 0 ? 0.0f : lux;
  doc["noise_db"]     = roundf(noiseDb * 100) / 100.0;
  doc["temp_c"]       = roundf(tempC * 100) / 100.0;
  doc["humidity"]     = roundf(humPct * 10) / 10.0;
  doc["air_quality"]  = roundf(airIdx * 10) / 10.0;
  doc["distance_cm"]  = roundf(distCm * 10) / 10.0;
  doc["presence"]     = pir == HIGH;
  doc["simulated"]    = false;
  doc["firmware"]     = "streamsense-esp32/0.3";

  char buffer[256];
  serializeJson(doc, buffer, sizeof(buffer));
  mqtt.publish(TOPIC_SENSORS, buffer);
}

// ---------- Setup ----------
void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.println("=== StreamSense ESP32: Sensor + MQTT + Discord ===");

  // Aktuator: set ke kondisi MATI dulu supaya tidak menyala sendiri
  pinMode(PIN_RELAY, OUTPUT);
  setFan(false);
  pinMode(PIN_MOSFET, OUTPUT);
  analogWrite(PIN_MOSFET, 0);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  pinMode(PIN_LED_ONAIR, OUTPUT);
  digitalWrite(PIN_LED_ONAIR, LOW);

  // ADC: 12 bit (0-4095), rentang sampai ~3.3V
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

  // PIR dan HC-SR04
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);

  // I2C
  Wire.begin(PIN_SDA, PIN_SCL);

  // BH1750
  bh1750Ok = lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE);
  Serial.println(bh1750Ok ? "BH1750 : OK" : "BH1750 : GAGAL (cek SDA/SCL dan 3.3V)");

  // OLED
  oledOk = display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  Serial.println(oledOk ? "OLED   : OK" : "OLED   : GAGAL (cek SDA/SCL, 3.3V, alamat 0x3C)");
  if (oledOk) {
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 0);
    display.println("StreamSense");
    display.println("Memulai...");
    display.display();
  }

  // DHT: mulai dua tipe, nanti auto-detect
  dht22.begin();
  dht11.begin();
  Serial.println("DHT    : mulai (auto-detect DHT22/DHT11)");

  // MQTT (disiapkan sebelum WiFi connect, aman)
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setCallback(mqttCallback);
  mqtt.setKeepAlive(30);
  mqtt.setBufferSize(512);

  // WiFi
  connectWiFi();
  if (WiFi.status() == WL_CONNECTED) ensureMqtt();

  Serial.println("PIR butuh sekitar 30-60 detik untuk pemanasan awal.");
  Serial.println("MQ-135 butuh pemanasan beberapa jam agar pembacaan stabil.");
  Serial.println("Ketik: f / l / o / b / t / i  (lihat daftar di atas file)");
  Serial.println("-------------------------------");
  delay(2000);  // beri waktu DHT siap sebelum pembacaan pertama
}

// ---------- Loop ----------
void loop() {
  handleSerialCommands();

  // Jaga WiFi tetap hidup (retry tiap 60 detik kalau putus)
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastWifiRetry > 60000UL) {
      lastWifiRetry = millis();
      connectWiFi();
    }
  }

  // Jaga koneksi MQTT tetap hidup
  if (WiFi.status() == WL_CONNECTED) {
    mqtt.loop();
    if (!mqtt.connected() && millis() > lastReconnect + 5000) {
      lastReconnect = millis();
      mqttOk = false;
      ensureMqtt();
    }
  }

  // DHT dibaca tiap 2,5 detik (auto-detect tipe), hasilnya disimpan
  if (millis() - lastDhtRead >= DHT_INTERVAL) {
    lastDhtRead = millis();
    dhtUpdate();
  }

  if (millis() - lastPrint < PRINT_INTERVAL) return;
  lastPrint = millis();

  // --- Baca sensor lain ---
  float lux  = bh1750Ok ? lightMeter.readLightLevel() : -1;
  int   pir  = digitalRead(PIN_PIR);
  float dist = readDistanceCm();
  int   noise = readNoiseLevel();
  int   mqRaw = readAirQualityRaw();
  // Tegangan asli di pin AO sebelum pembagi 1k + 2k (faktor 1.5)
  float mqVolt = (mqRaw / 4095.0f) * 3.3f * 1.5f;

  // --- Cetak ke Serial Monitor ---
  Serial.println("---------------------------------");
  Serial.printf("WiFi      : %s\n",
                WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString().c_str() : "belum connect");
  Serial.printf("MQTT      : %s\n", mqtt.connected() ? "connected" : "offline");

  Serial.print("Cahaya    : ");
  if (bh1750Ok && lux >= 0) { Serial.print(lux, 1); Serial.println(" lux"); }
  else Serial.println("tidak terbaca");

  Serial.print("Suhu      : ");
  if (isnan(lastTemp)) Serial.println("DHT gagal dibaca");
  else { Serial.print(lastTemp, 1); Serial.println(" C"); }

  Serial.print("Lembap    : ");
  if (isnan(lastHum)) Serial.println("DHT gagal dibaca");
  else { Serial.print(lastHum, 1); Serial.println(" %"); }

  Serial.print("PIR       : ");
  Serial.println(pir ? "ADA GERAKAN" : "tidak ada gerakan");

  Serial.print("Jarak     : ");
  if (dist < 0) Serial.println("tidak ada pantulan");
  else { Serial.print(dist, 1); Serial.println(" cm"); }

  Serial.print("Noise     : ");
  Serial.print(noise);
  Serial.println(" (relatif, 0-4095)");

  Serial.print("Udara MQ  : ");
  Serial.print(mqRaw);
  Serial.print(" (raw)  ~");
  Serial.print(mqVolt, 2);
  Serial.println(" V di pin AO");

  Serial.print("Aktuator  : Fan=");
  Serial.print(fanOn ? "ON" : "OFF");
  Serial.print("  LED strip=");
  Serial.print((LED_DUTY[ledStep] * 100) / 255);
  Serial.print("%  ON AIR=");
  Serial.println(onAirOn ? "ON" : "OFF");

  // --- Tampilkan di OLED ---
  updateOLED(lux, lastTemp, lastHum, pir, dist, noise, mqRaw);

  // --- Publish sensor via MQTT (tiap 2 detik) ---
  if (millis() - lastPublish >= PUBLISH_INTERVAL && mqtt.connected()) {
    lastPublish = millis();
    publishSensors(lux, lastTemp, lastHum, pir, dist, noise, mqRaw);
  }
}
