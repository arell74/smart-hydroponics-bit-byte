/*
  Membangun kerangka laporan akhir (.docx) sesuai tabel "Bagian" di
  panduan Study Case Stage 3 - SIC Batch 8. Beberapa bagian sudah diisi
  dari konteks proyek (tim, komponen, GPIO, dsb.), bagian yang perlu data
  hasil pengujian/training ditandai [ISI SETELAH ...] supaya tim tinggal
  melengkapi, bukan mulai dari nol.
*/
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, Table, TableRow,
  TableCell, WidthType, ShadingType, AlignmentType, BorderStyle,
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
    children: [new TextRun({ text: "SMART HYDROPONICS AIoT - ML EDITION", bold: true, size: 32 })],
    alignment: AlignmentType.CENTER, spacing: { after: 120 },
  }),
  new Paragraph({
    children: [new TextRun({
      text: "Klasifikasi Kondisi Hidroponik Selada (Normal/Waspada/Kritis) Berbasis ESP32, Machine Learning, MQTT, dan Dashboard Python",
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
    "Hidroponik adalah teknik budidaya tanaman tanpa tanah yang memanfaatkan larutan nutrisi " +
    "sebagai sumber hara. Selada (Lactuca sativa) dipilih karena umur panennya singkat dan " +
    "cocok untuk sistem hidroponik skala kecil, namun peka terhadap perubahan suhu, " +
    "kelembapan, ketinggian air, pH, dan konsentrasi nutrisi (PPM) secara bersamaan."
  ),
  p(
    "Pemantauan manual terhadap kelima parameter ini membuat respons terlambat saat kondisi " +
    "berubah, pekerjaan berulang yang melelahkan, dan tidak adanya data yang bisa dianalisis " +
    "untuk memahami pola kondisi tanaman dari waktu ke waktu."
  ),
  p(
    "Berbeda dari pendekatan rule-based (if-else ambang batas) yang umum dipakai pada sistem " +
    "IoT konvensional, proyek ini menerapkan Machine Learning untuk MENGKLASIFIKASIKAN kondisi " +
    "hidroponik ke dalam tiga kelas -- Normal, Waspada, dan Kritis -- berdasarkan pola gabungan " +
    "kelima parameter sekaligus, sehingga keputusan aktuator (kipas, pompa, buzzer) dihasilkan " +
    "dari hasil prediksi model, bukan logika ambang batas manual."
  ),
  p(
    "Berdasarkan arahan dosen pembimbing, sistem juga dilengkapi DOSING NUTRISI OTOMATIS " +
    "menggunakan pompa peristaltik: ketika konsentrasi nutrisi (PPM) terdeteksi terlalu rendah, " +
    "sistem menambahkan larutan nutrisi AB ke tandon secara otomatis tanpa intervensi manual, " +
    "dengan beberapa lapis pengaman untuk mencegah overdosis."
  ),
);

// ---------------- 2. Tujuan Proyek ----------------
children.push(
  h1("2. Tujuan Proyek"),
  h2("2.1 Masalah yang Diselesaikan"),
  bullet("Bagaimana mengklasifikasikan kondisi hidroponik selada (suhu, kelembapan, level air, pH, PPM) secara otomatis menggunakan Machine Learning, bukan ambang batas manual?"),
  bullet("Bagaimana menghubungkan sensor IoT sebagai input model untuk prediksi langsung (live prediction)?"),
  bullet("Bagaimana memastikan aktuator (kipas, pompa, buzzer) merespons HASIL PREDIKSI model, bukan pembacaan sensor mentah?"),
  bullet("Bagaimana mengotomasi koreksi konsentrasi nutrisi (PPM) memakai pompa dosing peristaltik tanpa risiko overdosis?"),
  h2("2.2 Target Output & Indikator Keberhasilan"),
  bullet("Model klasifikasi 3 kelas (Normal/Waspada/Kritis) dengan metrik evaluasi terdokumentasi (accuracy, precision, recall/F1, confusion matrix)."),
  bullet("Pipeline end-to-end: sensor -> dataset -> model training -> live prediction -> output aktuator + dashboard."),
  bullet("Dashboard Streamlit yang menampilkan data real-time, hasil prediksi, status dosing, dan grafik historis."),
  bullet("Sistem dosing nutrisi otomatis dengan pengaman berlapis (ambang PPM, cek level air, cooldown, batas per jam, dan hard cap durasi pulsa di firmware)."),
  h2("2.3 Komponen Input & Output"),
  bullet("Input: DHT11 (suhu, kelembapan), HC-SR04 (jarak permukaan air), sensor pH, sensor TDS/PPM."),
  bullet("Output: relay kipas, relay pompa sirkulasi, buzzer (alarm kondisi Kritis), relay pompa dosing nutrisi, dashboard Streamlit."),
);

// ---------------- 3. Komponen yang Digunakan ----------------
children.push(
  h1("3. Komponen yang Digunakan"),
  p("Daftar lengkap hardware dan software yang dipakai pada proyek ini:"),
  table(
    ["Komponen", "Jml", "Fungsi"],
    [
      ["ESP32 DevKit V1", "1", "Controller utama, pembaca sensor, pengendali relay, klien WiFi/MQTT"],
      ["DHT11", "1", "Mengukur suhu dan kelembapan udara"],
      ["HC-SR04", "1", "Mengukur jarak ke permukaan air tandon"],
      ["Sensor pH (analog + probe)", "1", "Mengukur keasaman larutan nutrisi"],
      ["Sensor TDS (analog + probe)", "1", "Mengukur konsentrasi nutrisi (PPM) larutan"],
      ["Modul relay", "3", "Saklar kipas, pompa sirkulasi, dan pompa dosing nutrisi"],
      ["Buzzer", "1", "Alarm kondisi Kritis"],
      ["Pompa peristaltik (dosing), 12V", "1", "Mendosing larutan nutrisi AB ke tandon utama secara otomatis"],
      ["Tandon larutan nutrisi AB + selang", "1 set", "Wadah sumber larutan yang didosing pompa peristaltik"],
      ["OLED 0,96\" I2C", "1", "Display status lokal"],
      ["Breadboard, kabel jumper", "-", "Prototyping"],
    ],
    [3200, 1200, 4960],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  p(
    "Catatan: channel relay ke-3 yang semula direncanakan untuk lampu tambahan (fitur ini " +
    "tidak dipakai di scope ML saat ini) dipakai ulang untuk pompa dosing nutrisi, sehingga " +
    "tidak perlu mengajukan modul relay tambahan ke dosen pembimbing.",
    { italics: true },
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  p("Software: Arduino IDE (firmware ESP32), Python (scikit-learn, pandas, joblib, paho-mqtt, Streamlit, Plotly), MQTT broker HiveMQ publik.", { italics: true }),
);

// ---------------- 4. Dataset & Labeling ----------------
children.push(
  h1("4. Dataset & Labeling"),
  h2("4.1 Metode Pengumpulan Data"),
  p(
    "Data dikumpulkan langsung dari sensor fisik (bukan dummy) menggunakan data_logger.py yang " +
    "berlangganan topik MQTT telemetry dan menyimpan setiap pembacaan ke CSV. Pengumpulan " +
    "dilakukan sambil sengaja mengubah kondisi fisik (memanaskan DHT11, mengangkat/menurunkan " +
    "permukaan air, mengganti konsentrasi larutan nutrisi) supaya dataset mencakup ketiga kelas."
  ),
  h2("4.2 Pelabelan"),
  p(
    "Label (Normal/Waspada/Kritis) dihasilkan otomatis oleh auto_label.py berdasarkan aturan " +
    "ambang batas per parameter, dengan label akhir = kondisi TERBURUK di antara kelima " +
    "parameter pada baris tersebut. Pendekatan ini dipakai untuk bootstrap label pada skala " +
    "ratusan baris yang tidak praktis dilabeli manual satu per satu."
  ),
  table(
    ["Parameter", "Normal", "Waspada", "Kritis"],
    [
      ["Suhu (°C)", "<= 32", "32 - 36", "> 36"],
      ["Kelembapan (%)", "<= 65", "65 - 78", "> 78"],
      ["Jarak air (cm)", "<= 180", "180 - 200", ">= 200"],
      ["pH", "5,5 - 6,5", "5,3-5,5 / 6,5-6,7", "< 5,3 / > 6,7"],
      ["PPM", "560 - 840", "450-560 / 840-950", "< 450 / > 950"],
    ],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  h2("4.3 Ringkasan Dataset"),
  placeholder("jumlah total baris dataset final (minimal 150), distribusi tiap kelas (Normal/Waspada/Kritis), dan rentang waktu pengumpulan data -- ambil dari output auto_label.py"),
  p("Contoh struktur dataset (dataset_berlabel.csv):"),
  table(
    ["timestamp", "suhu", "hum", "jarak", "ph", "ppm", "label"],
    [
      ["2026-12-05 10:00", "28.5", "60", "150", "6.0", "700", "Normal"],
      ["2026-12-05 10:05", "34.0", "70", "190", "5.4", "580", "Waspada"],
      ["2026-12-05 10:10", "38.0", "85", "220", "4.8", "400", "Kritis"],
    ],
    [1900, 1060, 1060, 1060, 1060, 1060, 2160],
  ),
);

// ---------------- 5. Skema Rangkaian ----------------
children.push(
  h1("5. Skema Rangkaian"),
  placeholder("foto wiring real hasil perakitan (boleh beberapa foto dari sudut berbeda) atau sketsa rangkaian"),
  h2("5.1 Pemetaan GPIO"),
  table(
    ["GPIO", "Fungsi", "Mode"],
    [
      ["18", "Relay kipas", "OUTPUT"],
      ["19", "Relay pompa sirkulasi", "OUTPUT"],
      ["23", "Buzzer", "OUTPUT"],
      ["4", "Relay pompa dosing nutrisi (pulsa)", "OUTPUT"],
      ["25", "HC-SR04 TRIG", "OUTPUT"],
      ["26", "HC-SR04 ECHO", "INPUT (pembagi tegangan)"],
      ["27", "DHT11 data", "Digital I/O"],
      ["35", "Sensor pH (analog)", "ADC1"],
      ["32", "Sensor TDS (analog)", "ADC1"],
      ["21", "I2C SDA (OLED)", "I2C"],
      ["22", "I2C SCL (OLED)", "I2C"],
    ],
  ),
);

// ---------------- 6. Alur Sistem ----------------
children.push(
  h1("6. Alur Sistem"),
  p("Diagram alur data: Sensor -> Dataset -> Model -> Prediksi -> Output", { bold: true }),
  bullet("Sensor: ESP32 membaca DHT11, HC-SR04, pH, TDS setiap 1 detik dan mempublikasikan telemetry JSON ke MQTT tiap 5 detik."),
  bullet("Dataset: data_logger.py mencatat telemetry ke CSV, lalu auto_label.py menambahkan label Normal/Waspada/Kritis."),
  bullet("Model: train_model.py melatih RandomForestClassifier dari dataset berlabel dan menyimpan model terlatih."),
  bullet("Prediksi: predict_service.py memuat model, berlangganan telemetry, menjalankan model.predict() secara live."),
  bullet("Output: predict_service.py mengirim perintah ON/OFF ke topik cmd/kipas, cmd/pompa, cmd/buzzer berdasarkan label prediksi; dashboard_ml.py menampilkan semuanya secara real-time."),
  bullet("Dosing nutrisi: secara paralel, predict_service.py mengecek nilai PPM mentah (bukan label klasifikasi) setiap telemetry masuk -- jika PPM rendah dan lolos semua pengaman (level air cukup, cooldown terlewati, belum melebihi batas per jam), kirim perintah PULSE ke cmd/dosing; firmware menjalankan pompa dosing selama durasi tetap lalu mati otomatis."),
);

// ---------------- 7. Penjelasan Logika Program ----------------
children.push(
  h1("7. Penjelasan Logika Program"),
  h2("7.1 Firmware ESP32 (esp32_hydroponics_ml.ino)"),
  p(
    "Firmware TIDAK menjalankan logika if-else untuk menentukan kondisi tanaman. Fungsinya " +
    "terbatas pada: membaca sensor tiap 1 detik, mempublikasikan telemetry JSON tiap 5 detik, " +
    "dan menggerakkan relay/buzzer sesuai perintah yang diterima dari topik cmd/* (yang berasal " +
    "dari predict_service.py). Satu-satunya pengaman lokal untuk kipas/pompa/buzzer: paksa pompa " +
    "sirkulasi mati bila sensor jarak air error (tidak ada pantulan HC-SR04 dalam 30ms), dan " +
    "fail-safe timeout 15 menit untuk mematikan aktuator bila tidak ada perintah baru."
  ),
  h2("7.2 predict_service.py"),
  p(
    "Berlangganan topik telemetry, membentuk vektor fitur [suhu, hum, jarak, ph, ppm] sesuai " +
    "urutan kolom saat training, menjalankan model.predict() dan model.predict_proba() untuk " +
    "label dan confidence, lalu menerjemahkan label menjadi perintah ON/OFF aktuator dan " +
    "mempublikasikannya kembali ke MQTT."
  ),
  h2("7.3 Dosing Nutrisi Otomatis -- Arsitektur Keamanan Berlapis"),
  p(
    "Dosing TIDAK memakai label 3 kelas hasil klasifikasi, karena label tersebut adalah status " +
    "GABUNGAN kelima parameter (kondisi TERBURUK), sehingga tidak cukup presisi untuk " +
    "menentukan parameter mana yang perlu dikoreksi. Dosing memakai pengecekan langsung pada " +
    "nilai PPM, dengan empat lapis pengaman yang bekerja independen satu sama lain:"
  ),
  bullet("Lapis 1 (predict_service.py): dosing hanya dipicu jika PPM < 560 (di bawah rentang Normal)."),
  bullet("Lapis 2 (predict_service.py): dosing DITAHAN jika level air tandon kritis rendah (jarak >= 200cm) -- supaya larutan yang tersisa tidak jadi terlalu pekat."),
  bullet("Lapis 3 (predict_service.py): cooldown minimum 5 menit antar dosing, dan maksimum 6 kali dosing per jam -- mengantisipasi sensor TDS rusak/salah baca terus-menerus."),
  bullet("Lapis 4 (firmware ESP32, PALING KRITIS): pompa dosing hanya bisa menyala sebagai PULSA berdurasi tetap (3 detik, non-blocking memakai millis()), lalu mati sendiri secara otomatis -- berapa pun perintah yang dikirim dan walau koneksi ke predict_service.py terputus di tengah jalan, pompa TIDAK PERNAH menyala lebih dari durasi pulsa tersebut."),
  p(
    "Durasi pulsa 3 detik adalah nilai awal yang HARUS dikalibrasi ulang sesuai debit (ml/detik) " +
    "pompa peristaltik yang sebenarnya dipakai, supaya satu pulsa setara dosis yang diinginkan " +
    "(lihat komentar TODO KALIBRASI pada esp32_hydroponics_ml.ino dan README proyek)."
  ),
  h2("7.4 Dashboard (dashboard_ml.py)"),
  p(
    "Berlangganan topik telemetry dan prediksi, menampilkan kartu sensor real-time, status " +
    "keempat aktuator (kipas, pompa, buzzer, pompa dosing), label prediksi + confidence, status " +
    "dosing (dipicu/ditahan beserta alasannya) dan grafik historis Plotly. Punya mode simulasi " +
    "untuk demo tanpa hardware (menghasilkan data acak per kelas) sesuai syarat panduan."
  ),
);

// ---------------- 8. Hasil Training Model ----------------
children.push(
  h1("8. Hasil Training Model"),
  placeholder("isi dari evaluasi_model.json hasil train_model.py: accuracy, precision, recall, f1-score, jumlah data train/test"),
  table(
    ["Metrik", "Nilai"],
    [
      ["Accuracy", "[ISI]"],
      ["Precision", "[ISI]"],
      ["Recall", "[ISI]"],
      ["F1-Score", "[ISI]"],
      ["Jumlah data latih", "[ISI]"],
      ["Jumlah data uji", "[ISI]"],
    ],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  placeholder("tempelkan gambar confusion_matrix.png hasil train_model.py di sini"),
  h2("Insight Hasil Model"),
  placeholder("analisis singkat: kelas mana yang paling sering salah diprediksi, kemungkinan penyebabnya (mis. data kelas tersebut sedikit), dan apakah hasil sudah memadai untuk deployment"),
);

// ---------------- 9. Hasil Pengujian ----------------
children.push(
  h1("9. Hasil Pengujian"),
  p("Pengujian dilakukan dengan mengubah kondisi fisik sensor secara langsung dan mengamati respons model serta aktuator."),
  table(
    ["ID", "Skenario", "Input/Kondisi", "Prediksi Model", "Respons Aktuator", "Status"],
    [
      ["TC-01", "Kondisi normal", "Suhu ~27°C, air cukup, pH/PPM normal", "[ISI]", "[ISI]", "[ISI]"],
      ["TC-02", "Suhu tinggi", "DHT11 dipanaskan > 36°C", "[ISI]", "[ISI]", "[ISI]"],
      ["TC-03", "Air rendah", "Tandon dikosongkan, jarak >= 200cm", "[ISI]", "[ISI]", "[ISI]"],
      ["TC-04", "pH ekstrem", "Larutan diubah pH < 5,3", "[ISI]", "[ISI]", "[ISI]"],
      ["TC-05", "PPM ekstrem", "Larutan diencerkan, PPM < 450", "[ISI]", "[ISI]", "[ISI]"],
      ["TC-06", "Kombinasi Kritis", "Suhu tinggi + air rendah bersamaan", "[ISI]", "[ISI]", "[ISI]"],
      ["TC-07", "Sensor air error", "HC-SR04 ditutup/dihalangi", "[ISI]", "Pompa paksa OFF (pengaman lokal)", "[ISI]"],
      ["TC-08", "Koneksi MQTT terputus", "WiFi/broker diputus sementara", "[ISI]", "Aktuator fail-safe OFF setelah 15 menit", "[ISI]"],
      ["TC-09", "Dashboard mode simulasi", "Toggle simulasi diaktifkan tanpa hardware", "-", "Dashboard tetap menampilkan data (simulasi)", "[ISI]"],
      ["TC-10", "Dosing terpicu", "Larutan diencerkan sampai PPM < 560, air tandon cukup", "-", "cmd/dosing=PULSE terkirim, relay dosing ON 3 detik lalu OFF sendiri", "[ISI]"],
      ["TC-11", "Dosing ditahan (air kritis)", "PPM < 560 TAPI jarak air >= 200cm", "-", "Dosing TIDAK terpicu, dashboard menampilkan alasan 'air tandon kritis rendah'", "[ISI]"],
      ["TC-12", "Dosing cooldown", "Setelah TC-10, telemetry PPM rendah masuk lagi < 5 menit kemudian", "-", "Dosing kedua DITAHAN, dashboard menampilkan sisa waktu cooldown", "[ISI]"],
      ["TC-13", "Pengaman pulsa firmware", "Kirim beberapa perintah PULSE beruntun ke cmd/dosing", "-", "Relay dosing tetap mati setelah 3 detik pertama, tidak diperpanjang", "[ISI]"],
    ],
    [700, 1800, 2500, 1400, 2000, 960],
  ),
  new Paragraph({ text: "", spacing: { after: 160 } }),
  placeholder("foto/screenshot bukti tiap skenario (Serial Monitor, dashboard, confusion matrix saat live)"),
);

// ---------------- 10. Integrasi IoT + AI ----------------
children.push(
  h1("10. Integrasi IoT + AI"),
  table(
    ["Komponen", "Implementasi"],
    [
      ["IoT Communication", "MQTT (broker.hivemq.com, port 1883), topik hidroponik/bitbyte_ml_uniku/*"],
      ["AI Inference", "Python (scikit-learn RandomForestClassifier) dijalankan di predict_service.py, bukan on-device ESP32"],
      ["Output", "Relay kipas, relay pompa, buzzer -- dipicu oleh label hasil prediksi"],
      ["Dosing Otomatis", "Relay pompa peristaltik -- dipicu oleh nilai PPM langsung + 4 lapis pengaman (lihat Bagian 7.3), bukan oleh label klasifikasi"],
      ["Monitoring Dashboard", "Streamlit (dashboard_ml.py), real-time + mode simulasi"],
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
      ["Rehan Janwar Pratama (Ketua)", "Integrasi sistem", "Koordinasi tim, integrasi hardware-software-ML, pengecekan akhir deliverable"],
      ["Melati Nurul Izzati", "Dokumentasi & pengujian", "Penyusunan laporan, skenario pengujian, pengumpulan screenshot/dataset"],
      ["Muhamad Farel Fauzan", "Firmware & hardware", "Wiring, kalibrasi sensor, firmware ESP32"],
      ["Rizky Riaadha Rismandana", "ML & dashboard", "Training model, predict_service.py, dashboard Streamlit"],
    ],
    [2600, 1800, 4960],
  ),
);

// ---------------- 12. Kendala & Solusi ----------------
children.push(
  h1("12. Kendala & Solusi"),
  placeholder(
    "isi dengan kendala nyata yang dialami tim, misalnya: keterbatasan komponen kit awal " +
    "(diselesaikan dengan pengajuan HC-SR04/sensor pH/TDS/relay tambahan ke dosen pembimbing), " +
    "kalibrasi sensor pH/TDS yang butuh beberapa kali percobaan, dataset awal tidak seimbang " +
    "antar kelas (diatasi dengan pengumpulan data terarah per kelas), dll."
  ),
);

// ---------------- 13. Pengembangan Lanjutan (Opsional) ----------------
children.push(
  h1("13. Pengembangan Lanjutan (Opsional)"),
  bullet("Menambah dosing pH+ dan pH- (koreksi keasaman dua arah) melengkapi dosing nutrisi yang sudah berjalan -- butuh 2 tandon larutan dan 2 pompa peristaltik tambahan, sesuai elemen PH+/PH- pada sketsa rancangan dosen yang belum diimplementasikan pada iterasi ini."),
  bullet("Memisahkan dosing Nutrisi A dan Nutrisi B (saat ini memakai satu larutan AB premix/gabungan) untuk kontrol rasio nutrisi yang lebih presisi."),
  bullet("Menambah fitur cahaya (LDR) kembali ke model untuk cakupan parameter yang lebih lengkap."),
  bullet("Edge deployment model ke Edge Impulse supaya inference bisa berjalan langsung di ESP32/ESP32-CAM tanpa bergantung pada Python."),
  bullet("Menyimpan data historis ke database untuk analisis tren pertumbuhan jangka panjang."),
  bullet("Notifikasi Telegram/WhatsApp saat kondisi Kritis terdeteksi atau saat dosing dipicu."),
  bullet("(Opsional) Integrasi LLM sebagai AI Assistant untuk menjelaskan hasil prediksi dan memberi rekomendasi berbasis konteks data -- lihat catatan di README proyek untuk arsitektur yang disarankan."),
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
