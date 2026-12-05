/*
  Smart Hydroponics AIoT - ML Edition
  Tim bit&byte - Universitas Kuningan / Samsung Innovation Campus Batch 8

  Firmware ESP32: membaca sensor (DHT11, HC-SR04, pH, TDS), mempublikasikan
  telemetry via MQTT, dan menerima perintah aktuator (kipas, pompa, buzzer,
  pompa dosing nutrisi) dari service prediksi ML di sisi Python
  (predict_service.py).

  PENTING - perbedaan dari versi rule-based sebelumnya:
  Firmware ini TIDAK menjalankan logika if-else untuk menentukan kondisi
  tanaman (Normal/Waspada/Kritis). Keputusan itu dihasilkan oleh model
  Machine Learning di predict_service.py, lalu dikirim balik ke firmware
  sebagai perintah ON/OFF biasa lewat topik cmd/*.

  Pengaman lokal (tetap berjalan walau predict_service.py atau jaringan
  terputus):
    1. Paksa pompa sirkulasi mati jika sensor jarak air error.
    2. Pompa dosing nutrisi (peristaltik) HANYA berjalan sebagai "pulsa"
       berdurasi tetap (DOSING_PULSA_MS) setiap menerima perintah PULSE,
       lalu mati sendiri -- tidak bisa dibuat menyala terus-menerus oleh
       perintah luar manapun. Ini mencegah overdosis larutan nutrisi
       walau ada bug di sisi Python atau koneksi tersangkut.

  Library yang dibutuhkan (install via Library Manager Arduino IDE):
    - DHT sensor library (Adafruit)
    - Adafruit Unified Sensor
    - PubSubClient
    - Adafruit SSD1306 + Adafruit GFX (kalau USE_OLED = 1)

  Sebelum upload:
    1. Isi WIFI_SSID, WIFI_PASSWORD di bawah.
    2. Kalibrasi ulang adcKePh() dan adcKePpm() (lihat komentar TODO KALIBRASI).
    3. Pastikan ID_PERANGKAT unik, karena broker.hivemq.com bersifat publik.
*/

#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <Wire.h>

#define USE_OLED 1   // set ke 0 kalau OLED/LCD I2C belum terpasang

#if USE_OLED
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#endif

// ---------------- Konfigurasi WiFi & MQTT ----------------
const char* WIFI_SSID     = "ISI_SSID_WIFI";
const char* WIFI_PASSWORD = "ISI_PASSWORD_WIFI";
const char* MQTT_HOST     = "broker.hivemq.com";
const int   MQTT_PORT     = 1883;
const char* ID_PERANGKAT  = "bitbyte_ml_uniku"; // ganti jika perlu, harus unik

String TOPIC_PREFIX, TOPIC_TELEMETRY, TOPIC_STATUS, TOPIC_PRED;
String TOPIC_CMD_KIPAS, TOPIC_CMD_POMPA, TOPIC_CMD_BUZZER, TOPIC_CMD_DOSING;

// ---------------- Pin ----------------
#define PIN_DHT          27
#define DHTTYPE          DHT11
#define PIN_TRIG         25
#define PIN_ECHO         26
#define PIN_PH           35
#define PIN_TDS          32
#define PIN_RELAY_KIPAS  18
#define PIN_RELAY_POMPA  19
#define PIN_BUZZER       23
#define PIN_RELAY_DOSING 4   // relay ke-3 (reuse channel yang sebelumnya untuk lampu)
#define PIN_SDA          21
#define PIN_SCL          22

#define RELAY_AKTIF_HIGH true // ganti ke false jika modul relaymu aktif-LOW

// Durasi satu "pulsa" dosing nutrisi. TODO KALIBRASI: ukur dulu debit pompa
// peristaltik-mu (ml per detik) dengan gelas ukur, lalu sesuaikan durasi ini
// supaya satu pulsa = volume dosis yang diinginkan (mis. 2-5 ml per pulsa).
const unsigned long DOSING_PULSA_MS = 3000;

DHT dht(PIN_DHT, DHTTYPE);
WiFiClient espClient;
PubSubClient mqtt(espClient);

#if USE_OLED
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
#endif

// ---------------- State aktuator ----------------
bool kipasOn = false, pompaOn = false, buzzerOn = false;
unsigned long lastCmdKipas = 0, lastCmdPompa = 0, lastCmdBuzzer = 0;
const unsigned long CMD_TIMEOUT = 15UL * 60UL * 1000UL; // 15 menit fail-safe

// State pompa dosing nutrisi: bekerja sebagai pulsa, bukan mode ON/OFF biasa.
bool dosingAktif = false;
unsigned long dosingMulaiMs = 0;

unsigned long lastBaca = 0, lastPublish = 0;
const unsigned long INTERVAL_BACA    = 1000;
const unsigned long INTERVAL_PUBLISH = 5000;

float suhu = NAN, hum = NAN;
long  jarakCm = -1;
float phValue = 0, tdsValue = 0;

// ---------------- Util sensor ----------------
long bacaJarakCm() {
  digitalWrite(PIN_TRIG, LOW);  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  long durasi = pulseIn(PIN_ECHO, HIGH, 30000); // timeout 30 ms
  if (durasi == 0) return -1; // dianggap error / tidak ada pantulan
  return durasi * 0.034 / 2;
}

float bacaRataAdc(int pin, int n = 16) {
  long total = 0;
  for (int i = 0; i < n; i++) { total += analogRead(pin); delay(2); }
  return (float)total / n;
}

float adcKePh(float adc) {
  // TODO KALIBRASI: dua konstanta ini WAJIB diganti hasil kalibrasi probe-mu
  // sendiri pakai larutan buffer pH 4 dan pH 7. Caranya (lihat README):
  //  1) celup probe ke buffer pH 7, catat nilai adc1
  //  2) celup probe ke buffer pH 4, catat nilai adc2
  //  3) hitung m = (4 - 7) / (adc2 - adc1); c = 7 - m * adc1
  const float m = -0.0140; // placeholder, BUKAN hasil kalibrasi asli
  const float c = 21.34;   // placeholder, BUKAN hasil kalibrasi asli
  return m * adc + c;
}

float adcKePpm(float adc) {
  // TODO KALIBRASI: sesuaikan dengan hasil kalibrasi larutan standar TDS
  // (mis. larutan 342 ppm / 500 ppm). Rumus di bawah rumus umum modul
  // DFRobot-like, dipakai sebagai titik awal sebelum dikalibrasi ulang.
  float tegangan = adc * 3.3 / 4095.0;
  float ppm = (133.42 * tegangan * tegangan * tegangan
               - 255.86 * tegangan * tegangan
               + 857.39 * tegangan) * 0.5;
  return ppm;
}

void pasangRelay(int pin, bool nyala) {
  digitalWrite(pin, (nyala == RELAY_AKTIF_HIGH) ? HIGH : LOW);
}

// ---------------- MQTT callback ----------------
void onMqttMessage(char* topic, byte* payload, unsigned int len) {
  String t = String(topic);
  String p; for (unsigned int i = 0; i < len; i++) p += (char)payload[i];
  p.trim(); p.toUpperCase();
  unsigned long now = millis();

  if (t == TOPIC_CMD_KIPAS) {
    if (p == "ON")  { kipasOn = true;  lastCmdKipas = now; }
    if (p == "OFF") { kipasOn = false; lastCmdKipas = now; }
  } else if (t == TOPIC_CMD_POMPA) {
    if (p == "ON")  { pompaOn = true;  lastCmdPompa = now; }
    if (p == "OFF") { pompaOn = false; lastCmdPompa = now; }
  } else if (t == TOPIC_CMD_BUZZER) {
    if (p == "ON")  { buzzerOn = true;  lastCmdBuzzer = now; }
    if (p == "OFF") { buzzerOn = false; lastCmdBuzzer = now; }
  } else if (t == TOPIC_CMD_DOSING) {
    if (p == "PULSE" && !dosingAktif) {
      dosingAktif = true;
      dosingMulaiMs = now;
      Serial.println("[DOSING] pulsa dimulai (" + String(DOSING_PULSA_MS) + " ms)");
    }
    // perintah PULSE diabaikan kalau sedang dosing -- mencegah perintah
    // bertubi-tubi memperpanjang durasi pulsa di luar batas aman.
  }
  Serial.println("[MQTT] perintah diterima: " + t + " = " + p);
}

void sambungUlangMqtt() {
  if (mqtt.connected()) return;
  String cid = "esp32_" + String((uint32_t)ESP.getEfuseMac(), HEX);
  if (mqtt.connect(cid.c_str(), NULL, NULL, TOPIC_STATUS.c_str(), 1, true, "offline")) {
    mqtt.subscribe(TOPIC_CMD_KIPAS.c_str());
    mqtt.subscribe(TOPIC_CMD_POMPA.c_str());
    mqtt.subscribe(TOPIC_CMD_BUZZER.c_str());
    mqtt.subscribe(TOPIC_CMD_DOSING.c_str());
    mqtt.publish(TOPIC_STATUS.c_str(), "online", true);
    Serial.println("[MQTT] tersambung ke broker");
  }
}

void failSafeTimeout() {
  unsigned long now = millis();
  if (kipasOn  && now - lastCmdKipas  > CMD_TIMEOUT) kipasOn = false;
  if (pompaOn  && now - lastCmdPompa  > CMD_TIMEOUT) pompaOn = false;
  if (buzzerOn && now - lastCmdBuzzer > CMD_TIMEOUT) buzzerOn = false;
}

void bacaSensor() {
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  if (!isnan(h) && !isnan(t)) { hum = h; suhu = t; }
  // kalau gagal baca, suhu/hum lama dipertahankan (lihat catatan Bagian 8.2 laporan asal)

  jarakCm  = bacaJarakCm();
  phValue  = adcKePh(bacaRataAdc(PIN_PH));
  tdsValue = adcKePpm(bacaRataAdc(PIN_TDS));
}

void terapkanPengaman() {
  // Pengaman lokal: paksa pompa mati jika sensor air error, supaya tidak
  // ada keputusan yang salah walau koneksi ke predict_service.py terputus.
  if (jarakCm < 0) pompaOn = false;
}

void kelolaDosing() {
  // Hard safety cap: pulsa dosing TIDAK PERNAH melebihi DOSING_PULSA_MS,
  // apa pun yang terjadi di sisi Python/jaringan. Non-blocking (pakai
  // millis(), bukan delay()) supaya loop() tetap responsif.
  if (dosingAktif && millis() - dosingMulaiMs >= DOSING_PULSA_MS) {
    dosingAktif = false;
    Serial.println("[DOSING] pulsa selesai, pompa dosing dimatikan");
  }
}

void gerakkanAktuator() {
  pasangRelay(PIN_RELAY_KIPAS, kipasOn);
  pasangRelay(PIN_RELAY_POMPA, pompaOn);
  pasangRelay(PIN_RELAY_DOSING, dosingAktif);
  digitalWrite(PIN_BUZZER, buzzerOn ? HIGH : LOW);
}

void tampilkanOled() {
#if USE_OLED
  oled.clearDisplay();
  oled.setCursor(0, 0);
  oled.printf("Suhu:%.1fC Hum:%.0f%%\n", suhu, hum);
  oled.printf("Air : %ld cm\n", jarakCm);
  oled.printf("pH  : %.2f\n", phValue);
  oled.printf("PPM : %.0f\n", tdsValue);
  oled.printf("K:%d P:%d B:%d D:%d\n", kipasOn, pompaOn, buzzerOn, dosingAktif);
  oled.printf("WiFi:%d MQTT:%d\n", WiFi.status() == WL_CONNECTED, mqtt.connected());
  oled.display();
#endif
}

void cetakSerial() {
  Serial.printf(
    "Suhu=%.1f Hum=%.0f Jarak=%ld pH=%.2f PPM=%.0f | Kipas=%d Pompa=%d Buzzer=%d Dosing=%d | WiFi=%d MQTT=%d\n",
    suhu, hum, jarakCm, phValue, tdsValue, kipasOn, pompaOn, buzzerOn, dosingAktif,
    WiFi.status() == WL_CONNECTED, mqtt.connected());
}

void publikasikanTelemetry() {
  String j = "{";
  j += "\"suhu\":" + (isnan(suhu) ? String("null") : String(suhu, 1)) + ",";
  j += "\"hum\":"  + (isnan(hum)  ? String("null") : String(hum, 0))  + ",";
  j += "\"jarak\":"+ (jarakCm < 0 ? String("null") : String(jarakCm)) + ",";
  j += "\"ph\":"   + String(phValue, 2) + ",";
  j += "\"ppm\":"  + String(tdsValue, 0) + ",";
  j += "\"kipas\":"  + String(kipasOn  ? 1 : 0) + ",";
  j += "\"pompa\":"  + String(pompaOn  ? 1 : 0) + ",";
  j += "\"buzzer\":" + String(buzzerOn ? 1 : 0) + ",";
  j += "\"dosing\":" + String(dosingAktif ? 1 : 0) + ",";
  j += "\"rssi\":"   + String(WiFi.RSSI()) + ",";
  j += "\"uptime\":" + String(millis() / 1000);
  j += "}";
  mqtt.publish(TOPIC_TELEMETRY.c_str(), j.c_str());
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_RELAY_KIPAS, OUTPUT);
  pinMode(PIN_RELAY_POMPA, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_RELAY_DOSING, OUTPUT);
  pasangRelay(PIN_RELAY_KIPAS, false);
  pasangRelay(PIN_RELAY_POMPA, false);
  pasangRelay(PIN_RELAY_DOSING, false);
  digitalWrite(PIN_BUZZER, LOW);

  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

  dht.begin();
  Wire.begin(PIN_SDA, PIN_SCL);

#if USE_OLED
  oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.println("Smart Hydroponics ML");
  oled.println("Menyambungkan WiFi...");
  oled.display();
#endif

  TOPIC_PREFIX     = String("hidroponik/") + ID_PERANGKAT + "/";
  TOPIC_TELEMETRY  = TOPIC_PREFIX + "telemetry";
  TOPIC_STATUS     = TOPIC_PREFIX + "status";
  TOPIC_PRED       = TOPIC_PREFIX + "prediksi";
  TOPIC_CMD_KIPAS  = TOPIC_PREFIX + "cmd/kipas";
  TOPIC_CMD_POMPA  = TOPIC_PREFIX + "cmd/pompa";
  TOPIC_CMD_BUZZER = TOPIC_PREFIX + "cmd/buzzer";
  TOPIC_CMD_DOSING = TOPIC_PREFIX + "cmd/dosing";

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) WiFi.reconnect();
  sambungUlangMqtt();
  mqtt.loop();

  unsigned long now = millis();

  // Dicek tiap putaran loop (bukan cuma tiap 1 detik) supaya pulsa dosing
  // dipotong setepat mungkin begitu DOSING_PULSA_MS tercapai.
  kelolaDosing();
  pasangRelay(PIN_RELAY_DOSING, dosingAktif);

  if (now - lastBaca >= INTERVAL_BACA) {
    lastBaca = now;
    bacaSensor();
    failSafeTimeout();
    terapkanPengaman();
    gerakkanAktuator();
    tampilkanOled();
    cetakSerial();
  }
  if (now - lastPublish >= INTERVAL_PUBLISH) {
    lastPublish = now;
    if (mqtt.connected()) publikasikanTelemetry();
  }
}
