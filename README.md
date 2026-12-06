# 🌱 Smart Hydroponics AIoT — ML Edition

Proyek **Smart Hydroponics AIoT** untuk pemantauan dan pengendalian tanaman **selada (*Lactuca sativa*)** berbasis **ESP32**, **MQTT**, **Machine Learning (`RandomForestClassifier`)**, dan **Dashboard Streamlit**.

Dikembangkan oleh **Tim Bit&Byte** — *Samsung Innovation Campus Batch 8 (Universitas Kuningan)*.

---

## ✨ Fitur Utama

- **Pemantauan Real-Time (IoT + MQTT):** Membaca sensor **pH H-101** (kalibrasi 3 titik, terisolasi listrik dari TDS), **TDS/PPM**, **Jarak Air HC-SR04**, serta **DHT11** (opsional) melalui ESP32 dan broker MQTT.
- **Klasifikasi 4 Kelas Berbasis AI/ML:** Model `RandomForestClassifier` memprediksi kondisi larutan ke dalam 4 kelas operasional (**Optimal**, **Perlu_Nutrisi**, **Perlu_Koreksi_pH**, **Air_Kurang**) beserta *confidence score*, lalu menggerakkan **Relay 8-Channel** & **3 Pilot Lamp** (Hijau, Kuning, Merah) murni berdasarkan hasil prediksi model.
- **Dosing & Refill Otomatis Terpisah (Pengaman Berlapis):** Mengendalikan pompa peristaltik **AB Mix A & AB Mix B** secara terpisah, pompa **pH- / pH+**, dan pompa **Refill Air Baku** dengan *cooldown*, batas pulsa per jam, dan *hard cap* durasi pulsa di firmware ESP32.
- **Dashboard Interaktif Streamlit (`dashboard/dashboard_ml.py`):**
  - **Indikator, Grafik, & Tabel:** Kartu KPI sensor + status, *progress bar*, *donut gauge* *confidence* & aktuator, grafik tren Plotly interaktif, dan tabel riwayat terfilter.
  - **Integrasi AI/ML & Input Form (`session_state`):** Mendukung prediksi *live* via MQTT, pemuatan/unggah model `.pkl`, **Mode Simulasi** tanpa hardware, serta **Form Uji Prediksi AI/ML** manual.
  - **Export & Multi-Pengguna:** Export data riwayat sensor dan hasil prediksi ke format **CSV** & **JSON**, serta siap diakses banyak pengguna melalui jaringan lokal (LAN) maupun Streamlit Community Cloud.

---

## 📁 Struktur Proyek

```text
smart-hydroponics-ml/
├── .streamlit/
│   └── config.toml                 # Konfigurasi server & tema terang Streamlit
├── dashboard/
│   ├── assets/
│   │   └── hero_hydroponics.jpg    # Ilustrasi hero isometrik dashboard
│   └── dashboard_ml.py             # Aplikasi dashboard Streamlit
├── data_collection/
│   ├── data_logger.py              # Mencatat telemetry MQTT ke CSV
│   ├── auto_label.py               # Memberi label otomatis 4 kelas operasional
│   └── synthetic_data_generator.py # Generator data uji coba pipeline (bukan dataset final)
├── docs/
│   ├── build_report.js             # Generator kerangka laporan .docx
│   └── Kerangka_Laporan_Smart_Hydroponics_ML.docx
├── firmware/
│   └── esp32_hydroponics_ml.ino    # Sketch Arduino untuk ESP32
├── ml/
│   ├── train_model.py              # Training & evaluasi model RandomForest
│   └── predict_service.py          # Layanan live inference MQTT & kontrol aktuator
├── .gitignore                      # Daftar file/folder yang tidak ikut ke GitHub
├── requirements.txt                # Dependensi Python proyek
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
1. **Flash Firmware ESP32:** Buka `firmware/esp32_hydroponics_ml.ino` di Arduino IDE, isi `WIFI_SSID`, `WIFI_PASSWORD`, konstanta kalibrasi pH/TDS, dan pastikan `ID_PERANGKAT` unik, lalu upload ke ESP32.
2. **Kumpulkan Dataset Asli (minimal 150 baris, 4 kelas):**
   ```bash
   cd data_collection
   python data_logger.py --out dataset_mentah.csv
   python auto_label.py --in dataset_mentah.csv --out dataset_berlabel.csv
   ```
3. **Latih & Bandingkan Model ML (Random Forest, Decision Tree, KNN, Logistic Regression):**
   ```bash
   cd ../ml
   python train_model.py --data ../data_collection/dataset_berlabel.csv
   ```
   Output: `hydroponics_model.pkl`, `confusion_matrix.png`, dan `evaluasi_model.json`.
4. **Jalankan Live Inference & Dashboard (2 terminal terpisah):**
   ```bash
   # Terminal 1 (subscribe hidroponik/sensor/data QoS 0 -> publish hidroponik/control/cmd QoS 1)
   cd ml
   python predict_service.py --model hydroponics_model.pkl

   # Terminal 2
   streamlit run dashboard/dashboard_ml.py
   ```

---

## 🌐 Menjalankan Dashboard untuk Pengguna Lain

- **Jaringan Lokal (Wi-Fi / LAN yang sama):**
  Konfigurasi `.streamlit/config.toml` sudah mengatur `address = "0.0.0.0"` dan `port = 8501`. Jalankan `streamlit run dashboard/dashboard_ml.py`, cek IP lokal Anda (`ip a` / `ipconfig`), lalu bagikan tautan `http://<IP-LOKAL>:8501`.
- **Publik via Streamlit Community Cloud:**
  Hubungkan repositori GitHub ini di [share.streamlit.io](https://share.streamlit.io) dengan *Main file path* `dashboard/dashboard_ml.py`.

---

## 🔒 Catatan Sebelum Push ke GitHub

- Jangan pernah mengunggah `.venv/`, `__pycache__/`, `node_modules/`, atau kredensial Wi-Fi/API asli (`WIFI_SSID` / `WIFI_PASSWORD` di `esp32_hydroponics_ml.ino` harus tetap berupa placeholder).
- Karena `broker.hivemq.com` bersifat publik, gunakan `ID_PERANGKAT` yang unik saat pengujian bersama tim.
