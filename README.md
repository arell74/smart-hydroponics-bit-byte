# 🌱 Smart Hydroponics AIoT — ML Edition

Proyek **Smart Hydroponics AIoT** untuk pemantauan dan pengendalian tandon tanaman **kangkung (*Ipomoea aquatica*)** berbasis **ESP32**, **MQTT**, **Machine Learning (`RandomForestClassifier`)**, dan **Dashboard Streamlit**.

Dikembangkan oleh **Tim Bit&Byte** — *Samsung Innovation Campus Batch 8 (Universitas Kuningan)*.

---

## ✨ Fitur Utama

- **Pemantauan Real-Time (IoT + MQTT):** Membaca sensor **Suhu Air DS18B20** (`suhu_air`, °C) dan **Ultrasonik HC-SR04** (`jarak`, cm) pada tandon melalui ESP32 dan broker MQTT.
- **Klasifikasi 4 Kelas Berbasis AI/ML:** Model `RandomForestClassifier` (dipilih dari perbandingan 4 kandidat model) memprediksi kondisi tandon ke dalam 4 kelas operasional (**Optimal**, **Waspada_Air**, **Suhu_Air_Abnormal**, **Air_Kurang**) beserta *confidence score*, lalu mengendalikan **1 Pompa Aquarium** & **2 Pompa Peristaltik** serta **3 Pilot Lamp** (Hijau, Kuning, Merah) berdasarkan hasil prediksi model.
- **Pengisian Air Tandon & Dosing Terpisah (Pengaman Berlapis):**
  - **Pompa Aquarium (1 unit):** Mengisi ulang air tandon otomatis saat status `Air_Kurang` dengan batas pulsa aman (`REFILL_PULSA_MS`), *cooldown*, serta pengaman anti-meluap (`JARAK_PENUH_AMAN_CM`) dan sensor-error cutoff di ESP32.
  - **Pompa Peristaltik 1 & 2 (2 unit):** Saluran terpisah untuk **AB Mix A** dan **AB Mix B** — dapat memicu pulsa otomatis setelah pengisian air (`AUTO_DOSING_SETELAH_REFILL=true`) maupun dikendalikan langsung lewat **Mode MANUAL** di dashboard.
- **Dashboard Interaktif Streamlit (`dashboard/dashboard_ml.py`):**
  - **Indikator, Grafik, & Tabel:** Kartu KPI Suhu Air, Jarak Ultrasonik, & Kapasitas Air (%), *donut gauge* *confidence* & status 3 pompa, grafik tren Plotly interaktif, kalibrasi ukuran tandon di sidebar, dan tabel riwayat terfilter.
  - **Mode AUTO (ML) & Mode MANUAL:** Operator bisa beralih antara kendali model ML dan kontrol manual tiap pompa secara langsung lewat MQTT QoS 1.
  - **Uji Prediksi AI/ML & Export:** Mendukung prediksi *live* via MQTT, pemuatan/unggah model `.pkl`, **Mode Simulasi** tanpa hardware, form uji prediksi manual, AI Assistant (Gemini), dan export **CSV** & **JSON**.

---

## 🔌 Pemetaan Pin Hardware (ESP32)

| Komponen | Pin ESP32 | Keterangan |
| --- | --- | --- |
| Sensor Suhu Air DS18B20 | GPIO 27 | OneWire (gunakan resistor pull-up 4.7kΩ ke 3.3V) |
| Sensor Ultrasonik HC-SR04 | GPIO 25 (TRIG), GPIO 26 (ECHO) | Pengukur jarak permukaan air tandon (cm) |
| Pompa Aquarium (Refill Air) | GPIO 18 | Relay CH1 — mengisi air tandon saat air kurang |
| Pompa Peristaltik 1 (AB Mix A) | GPIO 19 | Relay CH2 — dosing nutrisi A |
| Pompa Peristaltik 2 (AB Mix B) | GPIO 4 | Relay CH3 — dosing nutrisi B |
| Pilot Lamp Hijau / Kuning / Merah | GPIO 23, 14, 12 | Indikator Optimal, Waspada/Suhu, dan Air Kurang |
| LCD 16x2 I2C (Opsional) | GPIO 21 (SDA), GPIO 22 (SCL) | Tampilan lokal status sensor, pompa, & WiFi/MQTT |
| Tombol Panel (SET/UP/DOWN/RST) | GPIO 34, 36, 39, 13 | Navigasi halaman LCD & emergency stop (`RST`) |

---

## 📁 Struktur Proyek

```text
smart-hydroponics-bit-byte/
├── .streamlit/
│   └── config.toml                 # Konfigurasi server & tema terang Streamlit
├── dashboard/
│   ├── assets/
│   │   └── hero_hydroponics.jpg    # Ilustrasi hero isometrik dashboard
│   └── dashboard_ml.py             # Aplikasi dashboard Streamlit
├── data_collection/
│   ├── data_logger.py              # Mencatat telemetry MQTT (suhu_air, jarak) ke CSV
│   ├── auto_label.py               # Memberi label otomatis 4 kelas operasional tandon
│   └── synthetic_data_generator.py # Generator data uji coba pipeline (bukan dataset final)
├── docs/
│   ├── build_report.js             # Generator kerangka laporan .docx
│   └── Kerangka_Laporan_Smart_Hydroponics_ML.docx
├── firmware/
│   └── esp32_hydroponics_ml.ino    # Sketch Arduino untuk ESP32 (DS18B20, HC-SR04, 3 pompa)
├── ml/
│   ├── train_model.py              # Training & evaluasi 4 kandidat model ML
│   └── predict_service.py          # Layanan live inference MQTT & kontrol 3 pompa
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 🚀 Cara Menjalankan Proyek

### 1. Clone & Install Dependensi
```bash
git clone https://github.com/arell74/smart-hydroponics-bit-byte.git
cd smart-hydroponics-bit-byte

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Menjalankan Dashboard (Bisa Langsung Demo Tanpa Hardware)
```bash
streamlit run dashboard/dashboard_ml.py
```
Buka `http://localhost:8501`. Jika perangkat ESP32 belum terhubung, aktifkan **Mode Simulasi (tanpa hardware)** di sidebar atau gunakan menu **🤖 Uji Prediksi AI/ML** untuk menguji input sensor secara manual.

### 3. Menjalankan Pipeline Hardware + ML Lengkap
1. **Flash Firmware ESP32:** Buka `firmware/esp32_hydroponics_ml.ino` di Arduino IDE, install library `PubSubClient`, `LiquidCrystal_I2C`, `OneWire`, dan `DallasTemperature`, isi `WIFI_SSID`, `WIFI_PASSWORD`, dan pastikan `ID_PERANGKAT` unik, lalu upload ke ESP32.
2. **Sesuaikan Batas Tandon:** Sesuaikan `JARAK_AIR_WASPADA` dan `JARAK_AIR_KURANG` di `data_collection/auto_label.py` (default `20.0 cm` dan `25.0 cm`) dengan tinggi tandon Anda.
3. **Kumpulkan Dataset Asli (minimal 150 baris, 4 kelas):**
   ```bash
   cd data_collection
   python data_logger.py --out dataset_mentah.csv
   python auto_label.py --in dataset_mentah.csv --out dataset_berlabel.csv
   ```
4. **Latih & Bandingkan Model ML (Random Forest, Decision Tree, KNN, Logistic Regression):**
   ```bash
   cd ../ml
   python train_model.py --data ../data_collection/dataset_berlabel.csv
   ```
   Output: `hydroponics_model.pkl`, `confusion_matrix.png`, dan `evaluasi_model.json`.
5. **Jalankan Live Inference & Dashboard (2 terminal terpisah):**
   ```bash
   # Terminal 1 (subscribe hidroponik/sensor/data QoS 0 -> publish hidroponik/control/cmd QoS 1)
   cd ml
   python predict_service.py --model hydroponics_model.pkl

   # Terminal 2
   streamlit run dashboard/dashboard_ml.py
   ```

---

## 🔒 Catatan Sebelum Push ke GitHub

- Jangan pernah mengunggah `.venv/`, `__pycache__/`, `node_modules/`, atau kredensial Wi-Fi/API asli (`WIFI_SSID` / `WIFI_PASSWORD` di `esp32_hydroponics_ml.ino` harus tetap berupa placeholder).
- Karena `broker.hivemq.com` bersifat publik, gunakan `ID_PERANGKAT` yang unik saat pengujian bersama tim.
