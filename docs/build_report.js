/*
  Membangun kerangka laporan akhir (.docx) sesuai tabel "Bagian" di
  panduan Study Case Stage 3 - SIC Batch 8. Disinkronkan dengan spesifikasi
  hardware riil (Box Panel Custom, pH H-101, isolasi TDS/pH, LCD 16x2,
  Relay 8-Channel, 3 Pilot Lamp, 4 kelas ML, QoS 0/1 MQTT, dan AI Assistant).
*/
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, Table, TableRow,
  TableCell, WidthType, ShadingType, AlignmentType,
} = require("docx");
const fs = require("fs");

const TABLE_WIDTH = 9360; // DXA, muat di halaman Letter margin 1"

function cell(text, { header = false, width } = {}) {
  return new TableCell({
    width: { size: width, type: WidthType.DXA },
    shading: header ? { type: ShadingType.CLEAR, fill: "1F4E79" } : undefined,
    children: [new Paragraph({
      children: [new TextRun({
        text,
        bold: header,
        color: header ? "FFFFFF" : undefined,
        size: 20,
      })],
    })],
  });
}

function table(headers, rows, widths) {
  const colWidths = widths || headers.map(() => Math.floor(TABLE_WIDTH / headers.length));
  return new Table({
    width: { size: TABLE_WIDTH, type: WidthType.DXA },
    columnWidths: colWidths,
    rows: [
      new TableRow({ children: headers.map((h, i) => cell(h, { header: true, width: colWidths[i] })) }),
      ...rows.map((r) => new TableRow({ children: r.map((v, i) => cell(v, { width: colWidths[i] })) })),
    ],
  });
}

function h1(text) {
  return new Paragraph({ text, heading: HeadingLevel.HEADING_1 });
}
function h2(text) {
  return new Paragraph({ text, heading: HeadingLevel.HEADING_2 });
}
function p(text, opts = {}) {
  return new Paragraph({ children: [new TextRun({ text, ...opts })], spacing: { after: 160 } });
}
function placeholder(text) {
  return new Paragraph({
    children: [new TextRun({ text: `[ISI: ${text}]`, italics: true, color: "B00000" })],
    spacing: { after: 160 },
  });
}
function bullet(text) {
  return new Paragraph({ text, bullet: { level: 0 }, spacing: { after: 80 } });
}

const children = [];

// ---------------- Cover ----------------
children.push(
  new Paragraph({ text: "LAPORAN PROYEK", heading: HeadingLevel.TITLE, alignment: AlignmentType.CENTER }),
  new Paragraph({
    children: [new TextRun({ text: "Selection Phase 3 - AI: Crafting Thoughts for Machines", size: 24 })],
    alignment: AlignmentType.CENTER, spacing: { after: 120 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "Samsung Innovation Campus Batch 8", size: 22, italics: true })],
    alignment: AlignmentType.CENTER, spacing: { after: 400 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "SMART HYDROPONICS AIoT SYSTEM (SELADA / LETTUCE)", bold: true, size: 30 })],
    alignment: AlignmentType.CENTER, spacing: { after: 120 },
  }),
  new Paragraph({
    children: [new TextRun({
      text: "Klasifikasi Kondisi Larutan & Otomasi Dosing Berbasis ESP32, Machine Learning, MQTT QoS 0/1, Dashboard Streamlit, dan AI Assistant",
      size: 22,
    })],
    alignment: AlignmentType.CENTER, spacing: { after: 400 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "Disusun oleh Tim bit&byte", bold: true, size: 24 })],
    alignment: AlignmentType.CENTER, spacing: { after: 200 },
  }),
  table(
    ["Nama", "Peran"],
    [
      ["Rehan Janwar Pratama", "Ketua Tim"],
      ["Melati Nurul Izzati", "Anggota"],
      ["Rizky Riaadha Rismandana", "Anggota"],
      ["Muhamad Farel Fauzan", "Anggota"],
    ],
  ),
  new Paragraph({ text: "", spacing: { after: 400 } }),
  new Paragraph({
    children: [new TextRun({ text: "UNIVERSITAS KUNINGAN", bold: true, size: 24 })],
    alignment: AlignmentType.CENTER, spacing: { after: 80 },
  }),
  new Paragraph({
    children: [new TextRun({ text: "2026", size: 24 })],
    alignment: AlignmentType.CENTER,
  }),
  new Paragraph({ children: [new TextRun({ text: "", break: 1 })], pageBreakBefore: true }),
);

// ---------------- 1. Latar Belakang Masalah ----------------
children.push(
  h1("1. Latar Belakang Masalah"),
  p(
    "Hidroponik sirkulasi tertutup (closed-loop recirculating hydroponics) banyak digunakan untuk " +
    "budidaya Selada (Lactuca sativa) karena umur panennya singkat dan efisien air. Namun, selada " +
    "sangat peka terhadap kestabilan pH larutan (target ideal 5,5 - 6,2), kepekatan nutrisi (560 - 840 PPM), " +
    "serta ketersediaan level air di tandon utama."
  ),
  p(
    "Pemantauan manual membuat koreksi larutan terlambat, berisiko salah takar, dan tidak menghasilkan " +
    "rekaman data historis yang bisa dianalisis. Berbeda dari pendekatan rule-based (if-else ambang batas) " +
    "pada sistem IoT konvensional, proyek ini menerapkan Machine Learning untuk mengklasifikasikan kondisi " +
    "larutan ke dalam 4 kelas operasional -- Optimal, Perlu_Nutrisi, Perlu_Koreksi_pH, dan Air_Kurang -- " +
    "sehingga seluruh keputusan aktivasi Relay 8-Channel (pompa peristaltik AB Mix A, AB Mix B, pH-/pH+, " +
    "pompa refill, dan 3 Pilot Lamp) murni berasal dari hasil prediksi model ML."
  ),
);

// ---------------- 2. Tujuan Proyek ----------------
children.push(
  h1("2. Tujuan Proyek"),
  h2("2.1 Masalah yang Diselesaikan"),
  bullet("Bagaimana mengklasifikasikan kondisi larutan hidroponik selada (pH, PPM, level air, dan suhu/kelembapan) menggunakan Machine Learning, bukan logika if-else manual di ESP32?"),
  bullet("Bagaimana mencegah interferensi listrik (ground loop) antara probe pH H-101, sensor TDS, dan pompa AC 220V di dalam satu tandon?"),
  bullet("Bagaimana memisahkan jalur dosing Nutrisi AB Mix A dan AB Mix B serta koreksi pH-/pH+ secara otomatis tanpa risiko overdosis?"),
  bullet("Bagaimana menyajikan monitoring real-time, mode hardware, export data, dan AI Assistant berbasis LLM di dashboard Streamlit?"),
  h2("2.2 Target Output & Indikator Keberhasilan"),
  bullet("Model klasifikasi 4 kelas (Optimal, Perlu_Nutrisi, Perlu_Koreksi_pH, Air_Kurang) dengan perbandingan 4 kandidat model (Random Forest, Decision Tree, KNN, Logistic Regression) terdokumentasi dan tersimpan ke hydroponics_model.pkl."),
  bullet("Pipeline end-to-end: Sensor (terisolasi) -> MQTT QoS 0 (hidroponik/sensor/data) -> Live ML Inference -> MQTT QoS 1 (hidroponik/control/cmd) -> Relay 8-Channel + 3 Pilot Lamp + LCD 16x2 + Dashboard Streamlit."),
  bullet("Dashboard Streamlit dengan indikator, grafik tren, tabel terfilter, form input & session_state, Mode Hardware, export CSV/JSON, serta AI Assistant (Gemini API / Ollama)."),
  h2("2.3 Komponen Input & Output"),
  bullet("Input: Probe pH H-101 (BNC, kalibrasi 3 titik), sensor TDS/EC, ultrasonik HC-SR04, DHT11 (opsional), dan tombol navigasi panel (SET, UP, DOWN, RST)."),
  bullet("Output: Relay 8-Channel (Pompa Sirkulasi AC 220V, Pompa Peristaltik AB Mix A, AB Mix B, pH-, pH+, Pompa Refill Air), 3 Pilot Lamp (Hijau, Kuning, Merah), LCD 16x2 I2C, dan Dashboard Streamlit."),
);

// ---------------- 3. Komponen yang Digunakan ----------------
children.push(
  h1("3. Komponen yang Digunakan"),
  p("Seluruh perangkat dirakit ke dalam Box Panel Listrik Custom dengan pemisahan fisik jalur AC 220V dan DC 5V/12V:"),
  table(
    ["Komponen", "Jml", "Fungsi"],
    [
      ["ESP32 DevKit", "1", "Mikrokontroler utama, pembaca sensor terisolasi, klien WiFi/MQTT"],
      ["PSU Jaring 12V DC + Step-Down 5V", "1 set", "Catu daya pompa peristaltik (12V) dan ESP32/sensor stabil (5V)"],
      ["Probe pH H-101 (BNC) + Modul + Buffer", "1 set", "Mengukur keasaman larutan (kalibrasi 3 titik: 4.00, 6.86, 9.18)"],
      ["Sensor TDS / EC", "1", "Mengukur konsentrasi nutrisi terlarut (PPM) secara bergantian dengan pH"],
      ["Ultrasonik HC-SR04", "1", "Mengukur jarak permukaan air tandon utama"],
      ["DHT11 (Opsional)", "1", "Mengukur suhu & kelembapan udara sekitar panel/greenhouse"],
      ["Modul Relay 8-Channel (+2-Ch cadangan)", "1 set", "Mengendalikan pompa sirkulasi AC, pompa dosing, refill, & pilot lamp"],
      ["Pompa Peristaltik 12V DC", "3-4", "Jalur terpisah untuk AB Mix A, AB Mix B, pH Down (pH-), dan pH Up (pH+)"],
      ["Pompa Submersible AC 220V + Refill", "2", "Sirkulasi closed-loop ke 4 gully selada dan refill air baku"],
      ["LCD 16x2 I2C + Tombol (SET/UP/DOWN/RST)", "1 set", "Antarmuka panel (HMI) lokal dan emergency stop pulsa dosing"],
      ["Pilot Lamp (Hijau, Kuning, Merah)", "3", "Indikator visual Optimal (H), Warning/Dosing (K), dan Kritis/Air Kurang (M)"],
    ],
    [3200, 1200, 4960],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  p("Software: Arduino IDE (firmware ESP32), Python (scikit-learn, pandas, joblib, paho-mqtt, Streamlit, Plotly, requests), MQTT broker HiveMQ (QoS 0 & QoS 1), serta Google Gemini API / Ollama (opsional).", { italics: true }),
);

// ---------------- 4. Dataset & Labeling ----------------
children.push(
  h1("4. Dataset & Labeling"),
  h2("4.1 Metode Pengumpulan Data"),
  p(
    "Data dikumpulkan langsung dari pembacaan sensor riil di tandon utama (bukan data dummy) menggunakan " +
    "data_logger.py yang berlangganan topik hidroponik/sensor/data (QoS 0). Pengambilan data dilakukan " +
    "sambil sengaja mengubah kondisi fisik larutan (menurunkan level air, menambah/mengencerkan nutrisi, " +
    "menggeser pH) agar keempat kelas terwakili minimal 150 baris."
  ),
  h2("4.2 Pelabelan 4 Kelas Operasional"),
  p(
    "Label dihasilkan otomatis oleh auto_label.py berdasarkan target budidaya selada dengan prioritas " +
    "keselamatan operasional: (1) Air_Kurang, (2) Perlu_Koreksi_pH, (3) Perlu_Nutrisi, (4) Optimal."
  ),
  table(
    ["Kelas Label", "Kondisi Sensor", "Pilot Lamp", "Aksi Aktuator dari Model"],
    [
      ["Optimal", "pH 5,5-6,2, PPM >= 560, Air cukup", "Hijau ON", "Sirkulasi ON, semua dosing OFF"],
      ["Perlu_Nutrisi", "TDS/PPM < 560, Air cukup, pH ideal", "Kuning ON", "Pulsa AB Mix A & AB Mix B terpisah"],
      ["Perlu_Koreksi_pH", "pH < 5,5 atau pH > 6,2, Air cukup", "Kuning ON", "Pulsa pompa pH+ atau pH-"],
      ["Air_Kurang", "Jarak air >= 190 cm (tandon rendah)", "Merah ON", "Pulsa refill air baku, tahan dosing"],
    ],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  h2("4.3 Ringkasan Dataset"),
  placeholder("jumlah total baris dataset final (minimal 150), distribusi tiap kelas (Optimal, Perlu_Nutrisi, Perlu_Koreksi_pH, Air_Kurang), dan rentang waktu pengumpulan data"),
);

// ---------------- 5. Skema Rangkaian ----------------
children.push(
  h1("5. Skema Rangkaian & Aturan Isolasi Hardware"),
  placeholder("foto wiring riil Box Panel Listrik Custom (pemisahan jalur AC 220V dan DC 5V/12V, jarak probe pH-TDS 10-15 cm)"),
  h2("5.1 Pemetaan Pin & Relay 8-Channel"),
  table(
    ["GPIO ESP32", "Komponen / Channel", "Keterangan"],
    [
      ["35 (ADC1)", "Probe pH H-101 (BNC)", "Kalibrasi 3 titik (4.00, 6.86, 9.18)"],
      ["32 (ADC1) & 33", "Sensor TDS + PIN_TDS_PWR", "Daya TDS diputus saat membaca pH (anti ground loop)"],
      ["25 & 26", "HC-SR04 TRIG & ECHO", "Pengukur level air tandon utama"],
      ["27", "DHT11 (Opsional)", "Suhu & kelembapan udara"],
      ["21 & 22", "I2C SDA & SCL", "LCD 16x2 I2C (0x27)"],
      ["34, 36, 39, 13", "Tombol SET, UP, DOWN, RST", "Navigasi halaman LCD & emergency stop"],
      ["18, 19, 4, 16, 17, 5", "Relay CH1-CH6", "Sirkulasi AC, AB Mix A, AB Mix B, pH-, pH+, Refill Air"],
      ["23, 14, 12", "Pilot Lamp Hijau, Kuning, Merah", "Indikator status di tutup panel"],
    ],
  ),
);

// ---------------- 6. Alur Sistem ----------------
children.push(
  h1("6. Alur Sistem"),
  p("Diagram alur data: Sensor -> Dataset -> Model -> Prediksi -> Output", { bold: true }),
  bullet("Sensor (ESP32): Membaca HC-SR04, pH H-101, dan TDS secara bergantian (terisolasi), lalu mempublikasikan JSON ke topik hidroponik/sensor/data dengan QoS 0."),
  bullet("Dataset & Training: data_logger.py mencatat ke CSV, auto_label.py memberi 4 label kelas, train_model.py membandingkan 4 kandidat model dan menyimpan model terbaik ke hydroponics_model.pkl."),
  bullet("Live Inference (predict_service.py): Memuat hydroponics_model.pkl sekali saat inisialisasi, memprediksi kelas dari payload QoS 0, lalu mengirim perintah JSON aktuator & pilot lamp ke topik hidroponik/control/cmd dengan QoS 1."),
  bullet("Output & Dashboard: ESP32 menggerakkan Relay 8-Channel, Pilot Lamp, dan LCD 16x2; dashboard_ml.py menampilkan indikator, grafik, tabel, form uji manual, export CSV/JSON, serta AI Assistant (Gemini/Ollama)."),
);

// ---------------- 7. Penjelasan Logika Program ----------------
children.push(
  h1("7. Penjelasan Logika Program"),
  h2("7.1 Firmware ESP32 (esp32_hydroponics_ml.ino)"),
  p(
    "Firmware tidak menjalankan logika if-else untuk menentukan status larutan atau dosis. Pembacaan pH " +
    "dan TDS dilakukan bergantian dengan memutus daya modul TDS (PIN_TDS_PWR = LOW) selama pembacaan pH " +
    "H-101. Seluruh aktuator dikendalikan melalui callback MQTT pada topik hidroponik/control/cmd (QoS 1), " +
    "dengan hard safety cap durasi pulsa non-blocking (DOSING_PULSA_MS / REFILL_PULSA_MS) dan pengaman " +
    "error HC-SR04."
  ),
  h2("7.2 Training & Live Inference (train_model.py & predict_service.py)"),
  p(
    "train_model.py membandingkan Random Forest, Decision Tree, KNN, dan Logistic Regression, lalu " +
    "menyimpan model terbaik ke hydroponics_model.pkl via joblib.dump(). predict_service.py memuat model " +
    "dengan joblib.load() sebelum masuk loop MQTT, menerjemahkan label prediksi menjadi perintah pompa " +
    "AB Mix A/B terpisah, pH-/pH+, refill air, serta pilot lamp dengan lapisan pengaman cooldown dan batas " +
    "pulsa per jam."
  ),
  h2("7.3 Dashboard Streamlit & AI Assistant (dashboard_ml.py)"),
  p(
    "Menampilkan indikator KPI sensor, status aktuator & pilot lamp, donut gauge confidence, grafik tren " +
    "Plotly, tabel terfilter, form input uji prediksi (session_state), Mode Hardware, export CSV/JSON, " +
    "serta AI Assistant berbasis Gemini API / Ollama yang terhubung ke konteks sensor dan prediksi ML aktual."
  ),
);

// ---------------- 8. Hasil Training Model ----------------
children.push(
  h1("8. Hasil Training & Perbandingan Model"),
  placeholder("isi dari evaluasi_model.json hasil train_model.py: perbandingan 4 kandidat model + metrik model terbaik"),
  table(
    ["Kandidat Model", "Accuracy", "Precision", "Recall", "F1-Score"],
    [
      ["Random Forest", "[ISI]", "[ISI]", "[ISI]", "[ISI]"],
      ["Decision Tree", "[ISI]", "[ISI]", "[ISI]", "[ISI]"],
      ["KNN", "[ISI]", "[ISI]", "[ISI]", "[ISI]"],
      ["Logistic Regression", "[ISI]", "[ISI]", "[ISI]", "[ISI]"],
    ],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  placeholder("tempelkan gambar confusion_matrix.png hasil train_model.py di sini"),
  h2("Insight Hasil Model"),
  placeholder("analisis model terbaik yang tersimpan ke hydroponics_model.pkl dan evaluasi kesalahan antar kelas"),
);

// ---------------- 9. Hasil Pengujian ----------------
children.push(
  h1("9. Hasil Pengujian"),
  p("Pengujian dilakukan pada kondisi fisik larutan di tandon serta pengujian komunikasi MQTT QoS 0/1."),
  table(
    ["ID", "Skenario", "Input/Kondisi", "Prediksi Model", "Respons Aktuator & Pilot Lamp", "Status"],
    [
      ["TC-01", "Kondisi Optimal", "pH 5,8, PPM 700, air cukup", "[ISI]", "Pilot Hijau ON, pompa dosing OFF", "[ISI]"],
      ["TC-02", "Perlu Nutrisi", "PPM < 560, air cukup, pH ideal", "[ISI]", "Pilot Kuning ON, pulsa AB Mix A & B terpisah", "[ISI]"],
      ["TC-03", "Koreksi pH Turun", "pH > 6,2", "[ISI]", "Pilot Kuning ON, pulsa pompa pH- aktif", "[ISI]"],
      ["TC-04", "Koreksi pH Naik", "pH < 5,5", "[ISI]", "Pilot Kuning ON, pulsa pompa pH+ aktif", "[ISI]"],
      ["TC-05", "Air Tandon Kurang", "Jarak air >= 190 cm", "[ISI]", "Pilot Merah ON, pompa refill aktif, dosing ditahan", "[ISI]"],
      ["TC-06", "Isolasi Listrik pH-TDS", "Pembacaan pH vs TDS di tandon", "-", "Nilai pH stabil saat modul TDS diputus bergantian", "[ISI]"],
      ["TC-07", "Pengaman Cooldown & Pulsa", "Perintah berturut-turut < 5 menit", "-", "Pulsa ditahan cooldown; hard cap 3 detik di ESP32", "[ISI]"],
      ["TC-08", "Dashboard Mode Hardware & Export", "Toggle mode hardware + uji form + export", "-", "Grafik, tabel, indikator, dan CSV/JSON berjalan normal", "[ISI]"],
      ["TC-09", "AI Assistant (Gemini/Ollama)", "Tanya kondisi aktual di dashboard", "-", "Jawaban sesuai angka sensor & prediksi ML aktual", "[ISI]"],
    ],
    [700, 1700, 2200, 1400, 2400, 960],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  placeholder("foto/screenshot bukti tiap skenario (LCD 16x2, Serial Monitor, dashboard, pilot lamp, confusion matrix)"),
);

// ---------------- 10. Integrasi IoT + AI ----------------
children.push(
  h1("10. Integrasi IoT + AI"),
  table(
    ["Komponen", "Implementasi"],
    [
      ["IoT Communication", "MQTT HiveMQ (QoS 0 pada hidroponik/sensor/data, QoS 1 pada hidroponik/control/cmd)"],
      ["AI Inference", "Python scikit-learn (hydroponics_model.pkl dimuat sekali via joblib.load di predict_service.py)"],
      ["Output Fisik", "Relay 8-Channel (Sirkulasi AC, AB Mix A, AB Mix B, pH-, pH+, Refill Air) & 3 Pilot Lamp"],
      ["Dashboard & LLM", "Streamlit (indikator, grafik, tabel, form session_state, Mode Hardware, export, AI Assistant)"],
    ],
    [3000, 6360],
  ),
);

// ---------------- 11. Pembagian Peran Anggota Team ----------------
children.push(
  h1("11. Pembagian Peran Anggota Team"),
  table(
    ["Nama", "Peran", "Tanggung Jawab"],
    [
      ["Rehan Janwar Pratama (Ketua)", "Integrasi sistem", "Koordinasi tim, integrasi panel-software-ML, pengecekan akhir deliverable"],
      ["Melati Nurul Izzati", "Dokumentasi & pengujian", "Penyusunan laporan, skenario pengujian, pengumpulan dataset & screenshot"],
      ["Muhamad Farel Fauzan", "Firmware & hardware", "Box panel listrik, kalibrasi pH 3 titik, isolasi pH-TDS, firmware ESP32"],
      ["Rizky Riaadha Rismandana", "ML, dashboard & LLM", "Training 4 model, predict_service.py, dashboard Streamlit, AI Assistant"],
    ],
    [2600, 1800, 4960],
  ),
);

// ---------------- 12. Kendala & Solusi ----------------
children.push(
  h1("12. Kendala & Solusi"),
  placeholder(
    "isi dengan kendala nyata tim, misalnya: interferensi pembacaan pH akibat ground loop TDS/pompa AC " +
    "(diatasi dengan isolasi daya TDS bergantian & pemisahan jalur AC/DC), kalibrasi 3 titik pH H-101, " +
    "dan penyeimbangan dataset 4 kelas."
  ),
);

// ---------------- 13. Pengembangan Lanjutan (Opsional) ----------------
children.push(
  h1("13. Pengembangan Lanjutan (Opsional)"),
  bullet("Edge deployment model ke Edge Impulse / TensorFlow Lite Micro agar inference berjalan langsung di ESP32 tanpa ketergantungan jaringan."),
  bullet("Penyimpanan data historis jangka panjang ke database cloud (PostgreSQL / InfluxDB) untuk analisis tren pertumbuhan antar siklus panen."),
  bullet("Notifikasi otomatis Telegram/WhatsApp ketika status Air_Kurang atau anomali sensor terdeteksi."),
  bullet("Pengembangan AI Assistant multimodal untuk deteksi visual kesehatan daun selada melalui kamera ESP32-CAM."),
);

const doc = new Document({
  styles: {
    default: {
      document: { run: { font: "Arial", size: 22 } },
    },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", next: "Normal", run: { font: "Arial", size: 36, bold: true }, paragraph: { spacing: { after: 240 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", run: { font: "Arial", size: 28, bold: true, color: "1F4E79" }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", run: { font: "Arial", size: 24, bold: true, color: "2E75B6" }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true } },
    ],
  },
  sections: [
    {
      properties: {
        page: {
          size: { width: 12240, height: 15840 }, // US Letter
          margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 },
        },
      },
      children,
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("Kerangka_Laporan_Smart_Hydroponics_ML.docx", buf);
  console.log("Berhasil dibuat: Kerangka_Laporan_Smart_Hydroponics_ML.docx");
});
