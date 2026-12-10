/*
  Smart Hydroponics AIoT - ML Edition (Hardware Riil Edition)
  Tim bit&byte - Universitas Kuningan / Samsung Innovation Campus Batch 8

  Firmware ESP32 untuk sistem hidroponik tertutup (Selada / Lettuce) di dalam
  Box Panel Listrik Custom:
  - Sensor: pH H-101 (kalibrasi 3 titik: 4.00, 6.86, 9.18), TDS/EC, HC-SR04,
    dan DHT11 (opsional).
  - Isolasi Listrik pH & TDS: pembacaan bergantian dengan memutus daya modul
    TDS (PIN_TDS_PWR = LOW) saat membaca probe pH H-101 untuk mencegah ground loop.
  - HMI Panel: LCD 16x2 I2C + tombol navigasi (SET, UP, DOWN, RST) + 3 Pilot Lamp
    (Hijau, Kuning, Merah).
  - Aktuator (Relay 8-Channel): Pompa Sirkulasi AC 220V, Pompa Peristaltik AB Mix A,
    AB Mix B (terpisah), pH Down (pH-), pH Up (pH+), dan Pompa Refill Air Baku.

  PENTING (Syarat Wajib SIC Batch 8):
  Firmware ini DILARANG menjalankan logika if-else manual untuk menentukan
  kondisi tanaman atau memicu dosis nutrisi/pH. Seluruh keputusan aktuator dan
  pilot lamp berasal dari output prediksi model Machine Learning (predict_service.py)
  yang dikirim melalui topik MQTT cmd/*.

  Pengaman lokal perangkat keras (non-rule-based):
  1. Hard safety cap: semua pompa peristaltik (AB Mix A, AB Mix B, pH-, pH+) dan
     refill hanya berjalan sebagai PULSA berdurasi tetap (DOSING_PULSA_MS /
     REFILL_PULSA_MS) lalu mati otomatis -- tidak bisa menyala terus-menerus.
  2. Jika sensor jarak air HC-SR04 error (< 0), pompa sirkulasi & refill dipaksa
     aman OFF.
  3. Fail-safe timeout 15 menit jika koneksi ke predict_service.py terputus.
  4. Tombol RST berfungsi sebagai emergency stop lokal untuk menghentikan pulsa dosing.

  Library Arduino IDE yang dibutuhkan:
  - PubSubClient
  - LiquidCrystal_I2C
  - DHT sensor library (Adafruit) + Adafruit Unified Sensor (jika USE_DHT = 1)
*/

#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

#define USE_DHT 1
#if USE_DHT
#include <DHT.h>
#endif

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
#define PIN_TRIG         25
#define PIN_ECHO         26
#define PIN_DHT          27
#define DHTTYPE          DHT11
#define PIN_PH           35   // ADC1 - Probe pH H-101
#define PIN_TDS          32   // ADC1 - Probe TDS/EC
#define PIN_TDS_PWR      33   // Kontrol daya modul TDS (isolasi listrik saat baca pH)

// ---------------- Pemetaan Pin Tombol Navigasi Panel ----------------
#define PIN_BTN_SET      34   // Input-only (pakai pull-up eksternal 10k)
#define PIN_BTN_UP       36   // Input-only (pakai pull-up eksternal 10k)
#define PIN_BTN_DOWN     39   // Input-only (pakai pull-up eksternal 10k)
#define PIN_BTN_RST      13   // Input internal pull-up (Emergency stop / reset LCD)

// ---------------- Pemetaan Relay 8-Channel & Pilot Lamp ----------------
// Sesuaikan urutan GPIO dengan kabel ke modul Relay 8-Channel di box panel
#define PIN_RELAY_SIRKULASI 18  // CH1: Pompa Submersible AC 220V
#define PIN_RELAY_AB_A      19  // CH2: Pompa Peristaltik Nutrisi AB Mix A
#define PIN_RELAY_AB_B      4   // CH3: Pompa Peristaltik Nutrisi AB Mix B
#define PIN_RELAY_PH_DOWN   16  // CH4: Pompa Peristaltik pH Down (pH-)
#define PIN_RELAY_PH_UP     17  // CH5: Pompa Peristaltik pH Up (pH+)
#define PIN_RELAY_REFILL    5   // CH6: Pompa Refill Air Baku
#define PIN_PILOT_HIJAU     23  // CH7: Pilot Lamp Hijau (Optimal)
#define PIN_PILOT_KUNING    14  // CH8: Pilot Lamp Kuning (Warning / Dosing)
#define PIN_PILOT_MERAH     12  // Relay cadangan / CH tambahan: Pilot Lamp Merah (Air Kurang / Kritis)

#define RELAY_AKTIF_HIGH false  // Sebagian besar modul relay 8-ch aktif-LOW; ubah ke true jika aktif-HIGH

// ---------------- Konstanta Kalibrasi 3 Titik pH H-101 ----------------
// TODO KALIBRASI: Catat nilai rata-rata ADC (0-4095) saat probe dicelup ke
// larutan buffer standar pH 4.00, 6.86, dan 9.18 (bilas dengan akuades tiap pindah).
const float PH_ADC_400 = 3050.0; // placeholder ADC pada buffer pH 4.00
const float PH_ADC_686 = 2520.0; // placeholder ADC pada buffer pH 6.86
const float PH_ADC_918 = 2050.0; // placeholder ADC pada buffer pH 9.18

// ---------------- Konstanta Pulsa Pengaman Aktuator ----------------
// TODO KALIBRASI: Ukur debit pompa peristaltik (ml/detik) lalu sesuaikan.
const unsigned long DOSING_PULSA_MS = 3000;  // Hard cap pulsa nutrisi / pH (3 detik)
const unsigned long REFILL_PULSA_MS = 5000;  // Hard cap pulsa pompa refill air (5 detik)
const unsigned long CMD_TIMEOUT     = 15UL * 60UL * 1000UL; // Fail-safe 15 menit

LiquidCrystal_I2C lcd(0x27, 16, 2); // Ubah ke 0x3F jika alamat I2C LCD berbeda
WiFiClient espClient;
PubSubClient mqtt(espClient);
#if USE_DHT
DHT dht(PIN_DHT, DHTTYPE);
#endif

// ---------------- State Aktuator & Pulsa ----------------
struct PulsaPompa {
  int pin;
  bool aktif;
  unsigned long mulaiMs;
  unsigned long durasiMs;
  const char* nama;
};

PulsaPompa pompaAbA    = {PIN_RELAY_AB_A,    false, 0, DOSING_PULSA_MS, "AB_Mix_A"};
PulsaPompa pompaAbB    = {PIN_RELAY_AB_B,    false, 0, DOSING_PULSA_MS, "AB_Mix_B"};
PulsaPompa pompaPhDown = {PIN_RELAY_PH_DOWN, false, 0, DOSING_PULSA_MS, "pH_Down"};
PulsaPompa pompaPhUp   = {PIN_RELAY_PH_UP,   false, 0, DOSING_PULSA_MS, "pH_Up"};
PulsaPompa pompaRefill = {PIN_RELAY_REFILL,  false, 0, REFILL_PULSA_MS, "Refill_Air"};

bool sirkulasiOn = true; // Sirkulasi closed-loop default aktif saat tandon aman
bool pilotHijau = false, pilotKuning = false, pilotMerah = false;
bool modeManual = false; // false = AUTO (ML), true = MANUAL (Operator override)
unsigned long lastCmdSirkulasi = 0, lastCmdPilot = 0;

// ---------------- State Sensor & HMI ----------------
unsigned long lastBaca = 0, lastPublish = 0, lastBtnMs = 0;
const unsigned long INTERVAL_BACA    = 1500;
const unsigned long INTERVAL_PUBLISH = 5000;

float suhu = NAN, hum = NAN;
long  jarakCm = -1;
float phValue = 0.0, tdsValue = 0.0;
String lastPredLabel = "Menunggu";
float  lastPredConf  = 0.0;

int lcdHalaman = 0;
const int TOTAL_HALAMAN_LCD = 4;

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

void hentikanSemuaDosing() {
  PulsaPompa* daftar[] = {&pompaAbA, &pompaAbB, &pompaPhDown, &pompaPhUp, &pompaRefill};
  for (PulsaPompa* p : daftar) {
    p->aktif = false;
    pasangRelay(p->pin, false);
  }
  Serial.println("[SAFETY] Semua pulsa dosing/refill dihentikan");
}

// ---------------- Pembacaan Sensor & Isolasi Listrik ----------------
long bacaJarakCm() {
  digitalWrite(PIN_TRIG, LOW);  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  long durasi = pulseIn(PIN_ECHO, HIGH, 30000);
  if (durasi == 0) return -1;
  return durasi * 0.034 / 2;
}

float bacaRataAdc(int pin, int n = 20) {
  long total = 0;
  for (int i = 0; i < n; i++) {
    total += analogRead(pin);
    delay(3);
  }
  return (float)total / n;
}

float adcKePh3Titik(float adc) {
  // Interpolasi linear sepotong-sepotong 3 titik buffer (4.00, 6.86, 9.18)
  // Menangani arah kurva menaik maupun menurun tergantung modul pengkondisi sinyal
  bool menurun = (PH_ADC_400 > PH_ADC_918);
  bool diSegmenAsam = menurun ? (adc >= PH_ADC_686) : (adc <= PH_ADC_686);

  float ph;
  if (diSegmenAsam) {
    float span = PH_ADC_400 - PH_ADC_686;
    if (abs(span) < 1.0) return 6.86;
    ph = 6.86 + (adc - PH_ADC_686) * (4.00 - 6.86) / span;
  } else {
    float span = PH_ADC_918 - PH_ADC_686;
    if (abs(span) < 1.0) return 6.86;
    ph = 6.86 + (adc - PH_ADC_686) * (9.18 - 6.86) / span;
  }
  if (ph < 0.0) ph = 0.0;
  if (ph > 14.0) ph = 14.0;
  return ph;
}

float adcKePpm(float adc) {
  // Rumus standar konversi ADC -> tegangan -> TDS/PPM (kalibrasi ulang dengan larutan standar)
  float tegangan = adc * 3.3 / 4095.0;
  float kompensasiSuhu = (!isnan(suhu)) ? (1.0 + 0.02 * (suhu - 25.0)) : 1.0;
  float vKomp = tegangan / kompensasiSuhu;
  float ppm = (133.42 * vKomp * vKomp * vKomp
               - 255.86 * vKomp * vKomp
               + 857.39 * vKomp) * 0.5;
  return (ppm < 0.0) ? 0.0 : ppm;
}

void bacaSensorTerisolasi() {
#if USE_DHT
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  if (!isnan(h) && !isnan(t)) {
    hum = h;
    suhu = t;
  }
#endif

  jarakCm = bacaJarakCm();

  // LANGKAH 1: Matikan daya modul TDS agar tidak ada ground loop saat membaca pH H-101
  digitalWrite(PIN_TDS_PWR, LOW);
  delay(80); // waktu tunggu stabilisasi tegangan air & probe BNC
  phValue = adcKePh3Titik(bacaRataAdc(PIN_PH));

  // LANGKAH 2: Nyalakan modul TDS untuk membaca konsentrasi nutrisi, lalu matikan lagi
  digitalWrite(PIN_TDS_PWR, HIGH);
  delay(80);
  tdsValue = adcKePpm(bacaRataAdc(PIN_TDS));
  digitalWrite(PIN_TDS_PWR, LOW);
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
    Serial.println("[MODE] Beralih ke AUTO (Kendali Model ML)");
  }

  String origin = ambilJsonNilai(p, "origin");
  if (ambilJsonNilai(p, "stop_all") == "ON") {
    hentikanSemuaDosing();
  }

  // Perintah ML hanya dijalankan saat mode AUTO; perintah operator hanya saat mode MANUAL
  bool bolehEksekusi = (!modeManual && origin != "manual") || (modeManual && origin == "manual");
  if (!bolehEksekusi) return;

  String vSirk = ambilJsonNilai(p, "sirkulasi");
  if (vSirk == "ON")  { sirkulasiOn = true;  lastCmdSirkulasi = now; }
  if (vSirk == "OFF") { sirkulasiOn = false; lastCmdSirkulasi = now; }

  if (ambilJsonNilai(p, "ab_a") == "PULSE")    picuPulsa(pompaAbA);
  if (ambilJsonNilai(p, "ab_b") == "PULSE")    picuPulsa(pompaAbB);
  if (ambilJsonNilai(p, "ph_down") == "PULSE") picuPulsa(pompaPhDown);
  if (ambilJsonNilai(p, "ph_up") == "PULSE")   picuPulsa(pompaPhUp);
  if (ambilJsonNilai(p, "refill") == "PULSE" && jarakCm >= 0) picuPulsa(pompaRefill);

  String vH = ambilJsonNilai(p, "pilot_hijau");
  String vK = ambilJsonNilai(p, "pilot_kuning");
  String vM = ambilJsonNilai(p, "pilot_merah");
  if (vH.length() > 0) { pilotHijau = (vH == "ON");   lastCmdPilot = now; }
  if (vK.length() > 0) { pilotKuning = (vK == "ON");  lastCmdPilot = now; }
  if (vM.length() > 0) { pilotMerah = (vM == "ON");   lastCmdPilot = now; }
}

void sambungUlangMqtt() {
  if (mqtt.connected()) return;
  String cid = "esp32_" + String((uint32_t)ESP.getEfuseMac(), HEX);
  if (mqtt.connect(cid.c_str(), NULL, NULL, TOPIC_STATUS.c_str(), 1, true, "offline")) {
    // Subscribe topik perintah aktuator dengan QoS 1
    mqtt.subscribe(TOPIC_CONTROL_CMD, 1);
    mqtt.publish(TOPIC_STATUS.c_str(), "online", true);
    Serial.println("[MQTT] tersambung ke broker (subscribe QoS 1)");
  }
}

void terapkanPengamanLokal() {
  // Pengaman perangkat keras saat sensor ultrasonik error atau koneksi lama terputus
  if (jarakCm < 0) {
    sirkulasiOn = false;
    pompaRefill.aktif = false;
    pasangRelay(pompaRefill.pin, false);
  }
  unsigned long now = millis();
  if (lastCmdPilot > 0 && now - lastCmdPilot > CMD_TIMEOUT) {
    pilotHijau = false;
    pilotKuning = true; // tanda koneksi/prediksi idle lama
    pilotMerah = false;
  }
}

void perbaruiOutputStatis() {
  pasangRelay(PIN_RELAY_SIRKULASI, sirkulasiOn);
  pasangRelay(PIN_PILOT_HIJAU, pilotHijau);
  pasangRelay(PIN_PILOT_KUNING, pilotKuning);
  pasangRelay(PIN_PILOT_MERAH, pilotMerah);
}

// ---------------- HMI LCD 16x2 & Tombol ----------------
void tampilkanLcd() {
  lcd.clear();
  if (lcdHalaman == 0) {
    lcd.setCursor(0, 0);
    lcd.print("pH:"); lcd.print(phValue, 2);
    lcd.print(" PPM:"); lcd.print((int)tdsValue);
    lcd.setCursor(0, 1);
    lcd.print("Air:"); lcd.print(jarakCm); lcd.print("cm ");
    lcd.print(lastPredLabel.substring(0, 6));
  } else if (lcdHalaman == 1) {
    lcd.setCursor(0, 0);
    lcd.print("T:"); lcd.print(isnan(suhu) ? 0.0 : suhu, 1); lcd.print("C ");
    lcd.print("H:"); lcd.print(isnan(hum) ? 0.0 : hum, 0); lcd.print("%");
    lcd.setCursor(0, 1);
    lcd.print("WiFi:"); lcd.print(WiFi.status() == WL_CONNECTED ? "OK" : "NO");
    lcd.print(" MQTT:"); lcd.print(mqtt.connected() ? "OK" : "NO");
  } else if (lcdHalaman == 2) {
    lcd.setCursor(0, 0);
    lcd.print("A:"); lcd.print(pompaAbA.aktif);
    lcd.print(" B:"); lcd.print(pompaAbB.aktif);
    lcd.print(" -:"); lcd.print(pompaPhDown.aktif);
    lcd.print(" +:"); lcd.print(pompaPhUp.aktif);
    lcd.setCursor(0, 1);
    lcd.print("Rf:"); lcd.print(pompaRefill.aktif);
    lcd.print(" Sr:"); lcd.print(sirkulasiOn);
    lcd.print(modeManual ? " MAN " : " AUT ");
    lcd.print(pilotHijau ? "H" : (pilotKuning ? "K" : (pilotMerah ? "M" : "-")));
  } else {
    lcd.setCursor(0, 0);
    lcd.print("Kal pH 3-Titik:");
    lcd.setCursor(0, 1);
    lcd.print("4.00 / 6.86 /9.18");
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
    hentikanSemuaDosing();
    lcdHalaman = 0;
    tampilkanLcd();
  }
}

void cetakSerial() {
  Serial.printf(
    "pH=%.2f PPM=%.0f Jarak=%ld Suhu=%.1f Hum=%.0f | Sirk=%d A=%d B=%d pH-=%d pH+=%d Ref=%d | Pilot(H/K/M)=%d/%d/%d | Pred=%s | WiFi=%d MQTT=%d\n",
    phValue, tdsValue, jarakCm, suhu, hum,
    sirkulasiOn, pompaAbA.aktif, pompaAbB.aktif, pompaPhDown.aktif, pompaPhUp.aktif, pompaRefill.aktif,
    pilotHijau, pilotKuning, pilotMerah,
    lastPredLabel.c_str(), WiFi.status() == WL_CONNECTED, mqtt.connected());
}

void publikasikanTelemetry() {
  String j = "{";
  j += "\"suhu\":" + (isnan(suhu) ? String("null") : String(suhu, 1)) + ",";
  j += "\"hum\":"  + (isnan(hum)  ? String("null") : String(hum, 0))  + ",";
  j += "\"jarak\":"+ (jarakCm < 0 ? String("null") : String(jarakCm)) + ",";
  j += "\"ph\":"   + String(phValue, 2) + ",";
  j += "\"ppm\":"  + String(tdsValue, 0) + ",";
  j += "\"sirkulasi\":" + String(sirkulasiOn ? 1 : 0) + ",";
  j += "\"ab_a\":"      + String(pompaAbA.aktif ? 1 : 0) + ",";
  j += "\"ab_b\":"      + String(pompaAbB.aktif ? 1 : 0) + ",";
  j += "\"ph_down\":"   + String(pompaPhDown.aktif ? 1 : 0) + ",";
  j += "\"ph_up\":"     + String(pompaPhUp.aktif ? 1 : 0) + ",";
  j += "\"refill\":"    + String(pompaRefill.aktif ? 1 : 0) + ",";
  j += "\"pilot_hijau\":"  + String(pilotHijau ? 1 : 0) + ",";
  j += "\"pilot_kuning\":" + String(pilotKuning ? 1 : 0) + ",";
  j += "\"pilot_merah\":"  + String(pilotMerah ? 1 : 0) + ",";
  j += "\"mode\":\"" + String(modeManual ? "MANUAL" : "AUTO") + "\",";
  j += "\"rssi\":"   + String(WiFi.RSSI()) + ",";
  j += "\"uptime\":" + String(millis() / 1000);
  j += "}";
  mqtt.publish(TOPIC_SENSOR_DATA, j.c_str()); // QoS 0 default PubSubClient
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_TDS_PWR, OUTPUT);
  digitalWrite(PIN_TDS_PWR, LOW);

  pinMode(PIN_BTN_SET, INPUT);
  pinMode(PIN_BTN_UP, INPUT);
  pinMode(PIN_BTN_DOWN, INPUT);
  pinMode(PIN_BTN_RST, INPUT_PULLUP);

  int relayPins[] = {
    PIN_RELAY_SIRKULASI, PIN_RELAY_AB_A, PIN_RELAY_AB_B,
    PIN_RELAY_PH_DOWN, PIN_RELAY_PH_UP, PIN_RELAY_REFILL,
    PIN_PILOT_HIJAU, PIN_PILOT_KUNING, PIN_PILOT_MERAH
  };
  for (int pin : relayPins) {
    pinMode(pin, OUTPUT);
    pasangRelay(pin, false);
  }
  pasangRelay(PIN_RELAY_SIRKULASI, sirkulasiOn);

  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

#if USE_DHT
  dht.begin();
#endif
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("SmartHydro AIoT");
  lcd.setCursor(0, 1);
  lcd.print("Menyambung WiFi");

  TOPIC_STATUS = String("hidroponik/") + ID_PERANGKAT + "/status";

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  mqtt.setBufferSize(512); // cukup menampung payload JSON hidroponik/control/cmd
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) WiFi.reconnect();
  sambungUlangMqtt();
  mqtt.loop();

  // Kelola hard-cap durasi pulsa setiap putaran loop agar presisi
  kelolaPulsa(pompaAbA);
  kelolaPulsa(pompaAbB);
  kelolaPulsa(pompaPhDown);
  kelolaPulsa(pompaPhUp);
  kelolaPulsa(pompaRefill);
  cekTombolPanel();

  unsigned long now = millis();
  if (now - lastBaca >= INTERVAL_BACA) {
    lastBaca = now;
    bacaSensorTerisolasi();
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
