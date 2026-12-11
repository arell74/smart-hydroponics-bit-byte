/*
  Smart Hydroponics AIoT - ML Edition
  Tim bit&byte - Universitas Kuningan / Samsung Innovation Campus Batch 8

  Firmware ESP32 disesuaikan dengan hardware proyek:
  - Sensor:
    1. Sensor Suhu Air DS18B20 Waterproof (OneWire pada GPIO 27 + resistor pull-up 4.7k)
    2. Sensor Ultrasonik HC-SR04 (TRIG GPIO 25, ECHO GPIO 26) untuk level air tandon
  - Aktuator (Relay):
    1. Pompa Aquarium (1 unit)        : Pengisi / Refill air tandon saat air kurang
    2. Pompa Peristaltik 1 (AB Mix A) : Dosing nutrisi A
    3. Pompa Peristaltik 2 (AB Mix B) : Dosing nutrisi B
    4. 3 Pilot Lamp (Hijau, Kuning, Merah)
  - HMI Panel (opsional): LCD 16x2 I2C + tombol navigasi (SET, UP, DOWN, RST)

  PENTING (Syarat Wajib SIC Batch 8):
  Firmware ini DILARANG menjalankan logika if-else manual untuk menentukan
  status tanaman/tandon atau memicu pompa secara mandiri. Seluruh keputusan
  aktuator dan pilot lamp berasal dari output prediksi model Machine Learning
  (predict_service.py) yang dikirim melalui topik MQTT `hidroponik/control/cmd`.

  Pengaman lokal perangkat keras (non-rule-based):
  1. Hard safety cap: Pompa Peristaltik 1 & 2 hanya berjalan sebagai PULSA berdurasi
     tetap (DOSING_PULSA_MS); Pompa Aquarium saat AUTO berjalan sebagai PULSA
     berdurasi tetap (REFILL_PULSA_MS), dan saat MANUAL dibatasi timeout aman.
  2. Jika sensor ultrasonik error (jarakCm < 0) atau air sudah mencapai batas penuh
     (jarakCm <= JARAK_PENUH_AMAN_CM), Pompa Aquarium dipaksa OFF agar tandon tidak meluap.
  3. Fail-safe timeout 15 menit jika koneksi ke predict_service.py terputus.
  4. Tombol RST berfungsi sebagai emergency stop lokal untuk menghentikan semua pompa.

  Library Arduino IDE yang dibutuhkan:
  - PubSubClient
  - LiquidCrystal_I2C
  - OneWire
  - DallasTemperature
*/

#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <OneWire.h>
#include <DallasTemperature.h>

// ---------------- Konfigurasi WiFi & MQTT ----------------
// Jangan isi kredensial asli sebelum commit/push ke repositori publik!
const char* WIFI_SSID     = "ISI_SSID_WIFI";
const char* WIFI_PASSWORD = "ISI_PASSWORD_WIFI";
const char* MQTT_HOST     = "broker.hivemq.com";
const int   MQTT_PORT     = 1883;
const char* ID_PERANGKAT  = "bitbyte_ml_uniku"; // ganti unik per perangkat

const char* TOPIC_SENSOR_DATA = "hidroponik/sensor/data"; // QoS 0
const char* TOPIC_CONTROL_CMD = "hidroponik/control/cmd"; // QoS 1
String TOPIC_STATUS;

// ---------------- Pemetaan Pin Sensor & I2C ----------------
#define PIN_I2C_SDA      21
#define PIN_I2C_SCL      22
#define PIN_TRIG         25   // Ultrasonik HC-SR04 TRIG
#define PIN_ECHO         26   // Ultrasonik HC-SR04 ECHO
#define PIN_SUHU_AIR     27   // DS18B20 Waterproof (OneWire + pull-up 4.7k ke 3.3V)

// ---------------- Pemetaan Pin Tombol Navigasi Panel ----------------
#define PIN_BTN_SET      34   // Input-only (pakai pull-up eksternal 10k)
#define PIN_BTN_UP       36   // Input-only (pakai pull-up eksternal 10k)
#define PIN_BTN_DOWN     39   // Input-only (pakai pull-up eksternal 10k)
#define PIN_BTN_RST      13   // Input internal pull-up (Emergency stop / reset LCD)

// ---------------- Pemetaan Relay Pompa & Pilot Lamp ----------------
// Sesuaikan urutan GPIO dengan kabel ke modul Relay di box panel
#define PIN_RELAY_AQUARIUM       18  // CH1: Pompa Aquarium (Refill Air Tandon)
#define PIN_RELAY_PERISTALTIK_1  19  // CH2: Pompa Peristaltik 1 (Nutrisi AB Mix A)
#define PIN_RELAY_PERISTALTIK_2  4   // CH3: Pompa Peristaltik 2 (Nutrisi AB Mix B)
#define PIN_PILOT_HIJAU          23  // CH4: Pilot Lamp Hijau (Optimal)
#define PIN_PILOT_KUNING         14  // CH5: Pilot Lamp Kuning (Waspada / Suhu Abnormal)
#define PIN_PILOT_MERAH          12  // CH6: Pilot Lamp Merah (Air Kurang / Kritis)

#define RELAY_AKTIF_HIGH false  // Sebagian besar modul relay aktif-LOW; ubah ke true jika aktif-HIGH

// ---------------- Konstanta Pengaman Hardware ----------------
const long          JARAK_PENUH_AMAN_CM   = 5;       // Cutoff darurat anti-meluap (cm dari sensor ke air)
const unsigned long DOSING_PULSA_MS       = 3000;    // Hard cap pulsa Pompa Peristaltik 1 & 2 (3 detik)
const unsigned long REFILL_PULSA_MS       = 5000;    // Hard cap pulsa Pompa Aquarium AUTO (5 detik)
const unsigned long REFILL_MANUAL_MAX_MS  = 60000;   // Batas aman maksimal nyala kontinu manual (60 detik)
const unsigned long CMD_TIMEOUT           = 15UL * 60UL * 1000UL; // Fail-safe 15 menit

LiquidCrystal_I2C lcd(0x27, 16, 2); // Ubah ke 0x3F jika alamat I2C LCD berbeda
WiFiClient espClient;
PubSubClient mqtt(espClient);
OneWire oneWire(PIN_SUHU_AIR);
DallasTemperature sensorSuhuAir(&oneWire);

// ---------------- State Aktuator & Pulsa ----------------
struct PulsaPompa {
  int pin;
  bool aktif;
  unsigned long mulaiMs;
  unsigned long durasiMs;
  const char* nama;
};

PulsaPompa pompaAquarium     = {PIN_RELAY_AQUARIUM,      false, 0, REFILL_PULSA_MS, "Pompa_Aquarium"};
PulsaPompa pompaPeristaltik1 = {PIN_RELAY_PERISTALTIK_1, false, 0, DOSING_PULSA_MS, "Peristaltik_1"};
PulsaPompa pompaPeristaltik2 = {PIN_RELAY_PERISTALTIK_2, false, 0, DOSING_PULSA_MS, "Peristaltik_2"};

bool aquariumManualHold = false;
unsigned long aquariumManualStartMs = 0;

bool pilotHijau = false, pilotKuning = false, pilotMerah = false;
bool modeManual = false; // false = AUTO (ML), true = MANUAL (Operator override)
unsigned long lastCmdPilot = 0;

// ---------------- State Sensor & HMI ----------------
unsigned long lastBaca = 0, lastPublish = 0, lastBtnMs = 0;
const unsigned long INTERVAL_BACA    = 1500;
const unsigned long INTERVAL_PUBLISH = 5000;

float suhuAir = NAN;
long  jarakCm = -1;
String lastPredLabel = "Menunggu";

int lcdHalaman = 0;
const int TOTAL_HALAMAN_LCD = 3;

// ---------------- Helper Aktuator ----------------
void pasangRelay(int pin, bool nyala) {
  digitalWrite(pin, (nyala == RELAY_AKTIF_HIGH) ? HIGH : LOW);
}

void picuPulsa(PulsaPompa &p) {
  if (!p.aktif) {
    p.aktif = true;
    p.mulaiMs = millis();
    pasangRelay(p.pin, true);
    Serial.println(String("[PULSA] ") + p.nama + " mulai (" + p.durasiMs + " ms)");
  }
}

void kelolaPulsa(PulsaPompa &p) {
  if (p.aktif && millis() - p.mulaiMs >= p.durasiMs) {
    p.aktif = false;
    pasangRelay(p.pin, false);
    Serial.println(String("[PULSA] ") + p.nama + " selesai -> OFF");
  }
}

void hentikanSemuaPompa() {
  PulsaPompa* daftar[] = {&pompaAquarium, &pompaPeristaltik1, &pompaPeristaltik2};
  for (PulsaPompa* p : daftar) {
    p->aktif = false;
    pasangRelay(p->pin, false);
  }
  aquariumManualHold = false;
  Serial.println("[SAFETY] Semua pompa dihentikan");
}

bool pompaAquariumAktif() {
  return pompaAquarium.aktif || aquariumManualHold;
}

// ---------------- Pembacaan Sensor ----------------
long bacaJarakCm() {
  // Ambil median/rata dari 3 sampel valid untuk meredam noise permukaan air
  long sampel[3];
  int valid = 0;
  for (int i = 0; i < 3; i++) {
    digitalWrite(PIN_TRIG, LOW);  delayMicroseconds(2);
    digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
    digitalWrite(PIN_TRIG, LOW);
    long durasi = pulseIn(PIN_ECHO, HIGH, 30000);
    if (durasi > 0) {
      sampel[valid++] = (long)(durasi * 0.034 / 2.0);
    }
    delay(15);
  }
  if (valid == 0) return -1;
  if (valid == 1) return sampel[0];
  if (valid == 2) return (sampel[0] + sampel[1]) / 2;
  // Median 3 nilai
  if (sampel[0] > sampel[1]) { long t = sampel[0]; sampel[0] = sampel[1]; sampel[1] = t; }
  if (sampel[1] > sampel[2]) { long t = sampel[1]; sampel[1] = sampel[2]; sampel[2] = t; }
  if (sampel[0] > sampel[1]) { long t = sampel[0]; sampel[0] = sampel[1]; sampel[1] = t; }
  return sampel[1];
}

void bacaSemuaSensor() {
  jarakCm = bacaJarakCm();

  sensorSuhuAir.requestTemperatures();
  float t = sensorSuhuAir.getTempCByIndex(0);
  if (t != DEVICE_DISCONNECTED_C && t > -50.0 && t < 100.0) {
    suhuAir = t;
  } else {
    suhuAir = NAN;
  }
}

// ---------------- Helper Parsing JSON Ringan & MQTT Callback ----------------
String ambilJsonNilai(const String& json, const char* key) {
  String pola = String("\"") + key + "\"";
  int idx = json.indexOf(pola);
  if (idx < 0) return "";
  int colon = json.indexOf(':', idx + pola.length());
  if (colon < 0) return "";
  int q1 = json.indexOf('"', colon + 1);
  if (q1 < 0) return "";
  int q2 = json.indexOf('"', q1 + 1);
  if (q2 <= q1) return "";
  return json.substring(q1 + 1, q2);
}

void onMqttMessage(char* topic, byte* payload, unsigned int len) {
  String t = String(topic);
  if (t != TOPIC_CONTROL_CMD) return;

  String p;
  p.reserve(len + 1);
  for (unsigned int i = 0; i < len; i++) p += (char)payload[i];
  p.trim();
  unsigned long now = millis();

  String lbl = ambilJsonNilai(p, "label");
  if (lbl.length() > 0) lastPredLabel = lbl;

  String modeStr = ambilJsonNilai(p, "mode");
  if (modeStr == "MANUAL") {
    modeManual = true;
    Serial.println("[MODE] Beralih ke MANUAL (Operator override)");
  } else if (modeStr == "AUTO") {
    modeManual = false;
    aquariumManualHold = false;
    Serial.println("[MODE] Beralih ke AUTO (Kendali Model ML)");
  }

  if (ambilJsonNilai(p, "stop_all") == "ON") {
    hentikanSemuaPompa();
  }

  String origin = ambilJsonNilai(p, "origin");
  // Perintah ML hanya dijalankan saat mode AUTO; perintah operator hanya saat mode MANUAL
  bool bolehEksekusi = (!modeManual && origin != "manual") || (modeManual && origin == "manual");
  if (!bolehEksekusi) return;

  // Pompa Aquarium (dukung key `pompa_aquarium` maupun alias `refill`)
  String vAq = ambilJsonNilai(p, "pompa_aquarium");
  if (vAq.length() == 0) vAq = ambilJsonNilai(p, "refill");
  bool tandonAmanUntukIsi = (jarakCm >= 0 && jarakCm > JARAK_PENUH_AMAN_CM);

  if (vAq == "PULSE" && tandonAmanUntukIsi) {
    aquariumManualHold = false;
    picuPulsa(pompaAquarium);
  } else if (modeManual && vAq == "ON" && tandonAmanUntukIsi) {
    pompaAquarium.aktif = false;
    aquariumManualHold = true;
    aquariumManualStartMs = now;
    pasangRelay(PIN_RELAY_AQUARIUM, true);
    Serial.println("[MANUAL] Pompa_Aquarium -> ON");
  } else if (vAq == "OFF") {
    aquariumManualHold = false;
    pompaAquarium.aktif = false;
    pasangRelay(PIN_RELAY_AQUARIUM, false);
    Serial.println("[POMPA] Pompa_Aquarium -> OFF");
  }

  // Pompa Peristaltik 1 (AB Mix A) & Pompa Peristaltik 2 (AB Mix B)
  String vP1 = ambilJsonNilai(p, "peristaltik_1");
  if (vP1.length() == 0) vP1 = ambilJsonNilai(p, "ab_a");
  if (vP1 == "PULSE") picuPulsa(pompaPeristaltik1);

  String vP2 = ambilJsonNilai(p, "peristaltik_2");
  if (vP2.length() == 0) vP2 = ambilJsonNilai(p, "ab_b");
  if (vP2 == "PULSE") picuPulsa(pompaPeristaltik2);

  // Pilot Lamp
  String vH = ambilJsonNilai(p, "pilot_hijau");
  String vK = ambilJsonNilai(p, "pilot_kuning");
  String vM = ambilJsonNilai(p, "pilot_merah");
  if (vH.length() > 0) { pilotHijau = (vH == "ON");  lastCmdPilot = now; }
  if (vK.length() > 0) { pilotKuning = (vK == "ON"); lastCmdPilot = now; }
  if (vM.length() > 0) { pilotMerah = (vM == "ON");  lastCmdPilot = now; }
}

void sambungUlangMqtt() {
  if (mqtt.connected()) return;
  String cid = "esp32_" + String((uint32_t)ESP.getEfuseMac(), HEX);
  if (mqtt.connect(cid.c_str(), NULL, NULL, TOPIC_STATUS.c_str(), 1, true, "offline")) {
    mqtt.subscribe(TOPIC_CONTROL_CMD, 1);
    mqtt.publish(TOPIC_STATUS.c_str(), "online", true);
    Serial.println("[MQTT] tersambung ke broker (subscribe QoS 1)");
  }
}

void terapkanPengamanLokal() {
  unsigned long now = millis();
  // Pengaman anti-meluap & sensor ultrasonik error untuk Pompa Aquarium
  if (jarakCm < 0 || jarakCm <= JARAK_PENUH_AMAN_CM) {
    if (pompaAquariumAktif()) {
      pompaAquarium.aktif = false;
      aquariumManualHold = false;
      pasangRelay(PIN_RELAY_AQUARIUM, false);
      Serial.println("[SAFETY] Pompa Aquarium dimatikan (sensor error / tandon penuh)");
    }
  }
  // Batas aman nyala manual kontinu Pompa Aquarium
  if (aquariumManualHold && now - aquariumManualStartMs >= REFILL_MANUAL_MAX_MS) {
    aquariumManualHold = false;
    pasangRelay(PIN_RELAY_AQUARIUM, false);
    Serial.println("[SAFETY] Batas timeout manual Pompa Aquarium tercapai -> OFF");
  }
  // Fail-safe jika lama tidak menerima perintah dari predict_service.py
  if (lastCmdPilot > 0 && now - lastCmdPilot > CMD_TIMEOUT) {
    pilotHijau = false;
    pilotKuning = true;
    pilotMerah = false;
  }
}

void perbaruiOutputStatis() {
  pasangRelay(PIN_PILOT_HIJAU, pilotHijau);
  pasangRelay(PIN_PILOT_KUNING, pilotKuning);
  pasangRelay(PIN_PILOT_MERAH, pilotMerah);
}

// ---------------- HMI LCD 16x2 & Tombol ----------------
void tampilkanLcd() {
  lcd.clear();
  if (lcdHalaman == 0) {
    lcd.setCursor(0, 0);
    lcd.print("T.Air:");
    if (isnan(suhuAir)) lcd.print("ERR");
    else { lcd.print(suhuAir, 1); lcd.print("C"); }
    lcd.setCursor(0, 1);
    lcd.print("Jrk:");
    if (jarakCm < 0) lcd.print("ERR ");
    else { lcd.print(jarakCm); lcd.print("cm "); }
    lcd.print(lastPredLabel.substring(0, 7));
  } else if (lcdHalaman == 1) {
    lcd.setCursor(0, 0);
    lcd.print("WiFi:"); lcd.print(WiFi.status() == WL_CONNECTED ? "OK" : "NO");
    lcd.print(" MQTT:"); lcd.print(mqtt.connected() ? "OK" : "NO");
    lcd.setCursor(0, 1);
    lcd.print("Mode: "); lcd.print(modeManual ? "MANUAL" : "AUTO(ML)");
  } else {
    lcd.setCursor(0, 0);
    lcd.print("Aq:"); lcd.print(pompaAquariumAktif());
    lcd.print(" P1:"); lcd.print(pompaPeristaltik1.aktif);
    lcd.print(" P2:"); lcd.print(pompaPeristaltik2.aktif);
    lcd.setCursor(0, 1);
    lcd.print("Pilot: ");
    lcd.print(pilotHijau ? "HIJAU" : (pilotKuning ? "KUNING" : (pilotMerah ? "MERAH" : "-")));
  }
}

void cekTombolPanel() {
  if (millis() - lastBtnMs < 220) return;

  if (digitalRead(PIN_BTN_UP) == LOW || digitalRead(PIN_BTN_SET) == LOW) {
    lastBtnMs = millis();
    lcdHalaman = (lcdHalaman + 1) % TOTAL_HALAMAN_LCD;
    tampilkanLcd();
  } else if (digitalRead(PIN_BTN_DOWN) == LOW) {
    lastBtnMs = millis();
    lcdHalaman = (lcdHalaman - 1 + TOTAL_HALAMAN_LCD) % TOTAL_HALAMAN_LCD;
    tampilkanLcd();
  } else if (digitalRead(PIN_BTN_RST) == LOW) {
    lastBtnMs = millis();
    hentikanSemuaPompa();
    lcdHalaman = 0;
    tampilkanLcd();
  }
}

void cetakSerial() {
  Serial.printf(
    "SuhuAir=%.1fC Jarak=%ldcm | Aq=%d P1=%d P2=%d | Pilot(H/K/M)=%d/%d/%d | Pred=%s | WiFi=%d MQTT=%d\n",
    suhuAir, jarakCm,
    pompaAquariumAktif(), pompaPeristaltik1.aktif, pompaPeristaltik2.aktif,
    pilotHijau, pilotKuning, pilotMerah,
    lastPredLabel.c_str(), WiFi.status() == WL_CONNECTED, mqtt.connected());
}

void publikasikanTelemetry() {
  String j = "{";
  j += "\"suhu_air\":"       + (isnan(suhuAir) ? String("null") : String(suhuAir, 1)) + ",";
  j += "\"jarak\":"          + (jarakCm < 0 ? String("null") : String(jarakCm)) + ",";
  j += "\"pompa_aquarium\":" + String(pompaAquariumAktif() ? 1 : 0) + ",";
  j += "\"peristaltik_1\":"  + String(pompaPeristaltik1.aktif ? 1 : 0) + ",";
  j += "\"peristaltik_2\":"  + String(pompaPeristaltik2.aktif ? 1 : 0) + ",";
  j += "\"pilot_hijau\":"    + String(pilotHijau ? 1 : 0) + ",";
  j += "\"pilot_kuning\":"   + String(pilotKuning ? 1 : 0) + ",";
  j += "\"pilot_merah\":"    + String(pilotMerah ? 1 : 0) + ",";
  j += "\"mode\":\""         + String(modeManual ? "MANUAL" : "AUTO") + "\",";
  j += "\"rssi\":"           + String(WiFi.RSSI()) + ",";
  j += "\"uptime\":"         + String(millis() / 1000);
  j += "}";
  mqtt.publish(TOPIC_SENSOR_DATA, j.c_str()); // QoS 0 default PubSubClient
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);

  pinMode(PIN_BTN_SET, INPUT);
  pinMode(PIN_BTN_UP, INPUT);
  pinMode(PIN_BTN_DOWN, INPUT);
  pinMode(PIN_BTN_RST, INPUT_PULLUP);

  int relayPins[] = {
    PIN_RELAY_AQUARIUM, PIN_RELAY_PERISTALTIK_1, PIN_RELAY_PERISTALTIK_2,
    PIN_PILOT_HIJAU, PIN_PILOT_KUNING, PIN_PILOT_MERAH
  };
  for (int pin : relayPins) {
    pinMode(pin, OUTPUT);
    pasangRelay(pin, false);
  }

  sensorSuhuAir.begin();

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("SmartHydro AIoT");
  lcd.setCursor(0, 1);
  lcd.print("Menyambung WiFi");

  TOPIC_STATUS = String("hidroponik/") + ID_PERANGKAT + "/status";

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  mqtt.setBufferSize(512);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) WiFi.reconnect();
  sambungUlangMqtt();
  mqtt.loop();

  // Kelola hard-cap durasi pulsa setiap putaran loop agar presisi
  kelolaPulsa(pompaAquarium);
  kelolaPulsa(pompaPeristaltik1);
  kelolaPulsa(pompaPeristaltik2);
  cekTombolPanel();

  unsigned long now = millis();
  if (now - lastBaca >= INTERVAL_BACA) {
    lastBaca = now;
    bacaSemuaSensor();
    terapkanPengamanLokal();
    perbaruiOutputStatis();
    tampilkanLcd();
    cetakSerial();
  }
  if (now - lastPublish >= INTERVAL_PUBLISH) {
    lastPublish = now;
    if (mqtt.connected()) publikasikanTelemetry();
  }
}
