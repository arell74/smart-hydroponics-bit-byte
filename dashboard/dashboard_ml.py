"""
dashboard_ml.py
Dashboard Streamlit untuk Smart Hydroponics AIoT (ML Edition) dengan tata letak
modern agritech (hero isometrik, kartu indikator glassmorphic, grafik tren,
tabel terfilter, form interaktif, dan export data multi-pengguna).

Pemakaian:
    pip install -r requirements.txt
    streamlit run dashboard/dashboard_ml.py
"""
import base64
import html
import json
import os
import random
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

import pandas as pd
import paho.mqtt.client as mqtt
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    import joblib
except ImportError:
    joblib = None

st.set_page_config(
    page_title="Smart Hydroponics ML · Selada",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)

FITUR = [
    dict(k="suhu", n="Suhu Udara", u="°C", d=1),
    dict(k="hum", n="Kelembapan", u="%", d=0),
    dict(k="jarak", n="Jarak Air", u="cm", d=0),
    dict(k="ph", n="pH Larutan", u="", d=2),
    dict(k="ppm", n="Nutrisi (PPM)", u="ppm", d=0),
]
FITUR_KEYS = [f["k"] for f in FITUR]

AKTUATOR = [
    dict(k="sirkulasi", n="Sirkulasi AC"),
    dict(k="ab_a", n="AB Mix A"),
    dict(k="ab_b", n="AB Mix B"),
    dict(k="ph_down", n="Pompa pH-"),
    dict(k="ph_up", n="Pompa pH+"),
    dict(k="refill", n="Refill Air"),
]

PILOT_LAMPS = [
    dict(k="pilot_hijau", n="Hijau (Optimal)", emoji="🟢"),
    dict(k="pilot_kuning", n="Kuning (Koreksi)", emoji="🟡"),
    dict(k="pilot_merah", n="Merah (Kritis)", emoji="🔴"),
]

KELAS_OP = ["Optimal", "Perlu_Nutrisi", "Perlu_Koreksi_pH", "Air_Kurang"]
WARNA_LABEL = {
    "Optimal": "green",
    "Perlu_Nutrisi": "orange",
    "Perlu_Koreksi_pH": "orange",
    "Air_Kurang": "red",
    "Normal": "green",
    "Waspada": "orange",
    "Kritis": "red",
}
HEX_LABEL = {
    "Optimal": "#12944E",
    "Perlu_Nutrisi": "#D97706",
    "Perlu_Koreksi_pH": "#EA580C",
    "Air_Kurang": "#DC2626",
    "Normal": "#12944E",
    "Waspada": "#EA580C",
    "Kritis": "#DC2626",
}
BG_LABEL = {
    "Optimal": "#DCFCE7",
    "Perlu_Nutrisi": "#FEF3C7",
    "Perlu_Koreksi_pH": "#FFEDD5",
    "Air_Kurang": "#FEE2E2",
    "Normal": "#DCFCE7",
    "Waspada": "#FFEDD5",
    "Kritis": "#FEE2E2",
}

PH_MIN_IDEAL = 5.5
PH_MAX_IDEAL = 6.2
PH_TARGET_TENGAH = 5.85
PPM_BATAS_DOSING = 560
JARAK_AIR_KURANG = 190
MAX_DOSES_PER_HOUR = 6

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
HERO_IMAGE_PATH = BASE_DIR / "assets" / "hero_hydroponics.jpg"
DEFAULT_MODEL_PATHS = [
    BASE_DIR / "hydroponics_model.pkl",
    ROOT_DIR / "ml" / "hydroponics_model.pkl",
    Path("hydroponics_model.pkl"),
    BASE_DIR / "model_hidroponik.pkl",
    ROOT_DIR / "ml" / "model_hidroponik.pkl",
    Path("model_hidroponik.pkl"),
]


def get_config(key, default):
    """Membaca konfigurasi dari st.secrets (jika ada) atau environment variables."""
    try:
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.getenv(key, default)


class State:
    """Menyimpan state telemetry & prediksi MQTT secara thread-safe."""

    def __init__(self):
        self.lock = threading.Lock()
        self.hist = deque(maxlen=1500)
        self.last = None
        self.last_ts = 0.0
        self.pred = None
        self.mqtt_ok = False
        self.dosing_count = 0


def init_session_state():
    """Inisialisasi seluruh kunci session_state per pengguna."""
    defaults = {
        "mqtt_host": str(get_config("MQTT_HOST", "broker.hivemq.com")),
        "mqtt_port": int(get_config("MQTT_PORT", "1883")),
        "mqtt_dev": str(get_config("MQTT_DEVICE", "bitbyte_ml_uniku")),
        "mqtt_sensor_topic": str(get_config("MQTT_SENSOR_TOPIC", "hidroponik/sensor/data")),
        "mqtt_control_topic": str(get_config("MQTT_CONTROL_TOPIC", "hidroponik/control/cmd")),
        "sim_hist": deque(maxlen=500),
        "sim_dosing_count": 0,
        "sim_last_pred": None,
        "manual_preds": [],
        "filter_labels": [*KELAS_OP, "Belum diprediksi"],
        "table_limit": 100,
        "catatan_sesi": "",
        "trend_metric": "Semua (Normalisasi)",
        "trend_minutes": 15,
        "active_menu": "monitoring",
        "control_mode": "AUTO",
        "manual_actuators": {
            "sirkulasi": 1,
            "ab_a": 0,
            "ab_b": 0,
            "ph_down": 0,
            "ph_up": 0,
            "refill": 0,
            "pilot_hijau": 0,
            "pilot_kuning": 1,
            "pilot_merah": 0,
        },
        "manual_cmd_log": [],
        "ai_messages": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


@st.cache_data
def load_hero_base64(path_str):
    """Membaca gambar hero menjadi data URI base64 agar rendering aman di HTML."""
    p = Path(path_str)
    if not p.exists():
        return ""
    raw = p.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def render_html(markup):
    """Membersihkan indentasi agar Markdown tidak salah mengira HTML sebagai blok kode."""
    cleaned = "\n".join(line.lstrip() for line in markup.splitlines())
    st.markdown(cleaned, unsafe_allow_html=True)


def inject_custom_css():
    """Menyuntikkan gaya botanical pastel, kartu glassmorphic, dan pill UI."""
    render_html("""
    <style>
    .stApp {
        background: linear-gradient(145deg, #E8F4E2 0%, #D9ECD0 48%, #EEF7E9 100%);
        color: #142419;
    }
    [data-testid="stHeader"] {
        background: transparent !important;
    }
    .block-container,
    [data-testid="stMainBlockContainer"] {
        padding-top: 2.5rem !important;
        padding-bottom: 2.5rem !important;
        max-width: 1320px;
    }
    /* Sidebar bergaya rail putih lembut */
    [data-testid="stSidebar"] {
        background: #F6FBF3;
        border-right: 1px solid rgba(20, 36, 25, 0.08);
    }
    /* Tombol menu navigasi di sidebar */
    [data-testid="stSidebar"] .stButton > button {
        border-radius: 14px !important;
        justify-content: flex-start !important;
        padding: 0.6rem 0.9rem !important;
        font-weight: 600 !important;
        font-size: 0.9rem !important;
        transition: all 0.18s ease !important;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background: #E3F3E8 !important;
        color: #12944E !important;
        border: 1px solid rgba(18, 148, 78, 0.28) !important;
        box-shadow: 0 3px 10px rgba(18, 148, 78, 0.10) !important;
    }
    [data-testid="stSidebar"] .stButton > button[kind="secondary"] {
        background: transparent !important;
        color: #465A4D !important;
        border: 1px solid transparent !important;
    }
    [data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
        background: rgba(18, 148, 78, 0.07) !important;
        color: #142419 !important;
    }
    [data-testid="stSidebar"] .stFormSubmitButton > button {
        border-radius: 999px !important;
    }
    /* Kontainer putih / glassmorphic standar */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(255, 255, 255, 0.88);
        border: 1px solid rgba(20, 36, 25, 0.07) !important;
        border-radius: 20px !important;
        box-shadow: 0 8px 24px rgba(20, 36, 25, 0.04);
    }
    /* Tombol pill */
    .stDownloadButton > button, .stButton > button, .stFormSubmitButton > button {
        border-radius: 999px !important;
        font-weight: 600 !important;
    }
    /* Hero Banner dengan gambar isometrik + floating card */
    .hero-shell {
        position: relative;
        border-radius: 26px;
        overflow: hidden;
        min-height: 295px;
        padding: 26px 28px 22px 28px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        background-color: #DDF0D4;
        background-size: cover;
        background-position: center right;
        box-shadow: 0 14px 36px rgba(20, 36, 25, 0.08);
        border: 1px solid rgba(255, 255, 255, 0.65);
        margin-bottom: 14px;
    }
    .hero-top-row {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 16px;
        flex-wrap: wrap;
    }
    .hero-greeting {
        max-width: 440px;
        background: rgba(255, 255, 255, 0.62);
        -webkit-backdrop-filter: blur(10px);
        backdrop-filter: blur(10px);
        padding: 14px 18px;
        border-radius: 18px;
        border: 1px solid rgba(255, 255, 255, 0.75);
    }
    .hero-greeting h2 {
        margin: 0 0 4px 0;
        font-size: 1.55rem;
        font-weight: 750;
        color: #142419;
        line-height: 1.2;
    }
    .hero-greeting p {
        margin: 0;
        font-size: 0.9rem;
        color: #465A4D;
    }
    .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        margin-top: 10px;
        padding: 5px 12px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background: rgba(255, 255, 255, 0.92);
        color: #1F3526;
        border: 1px solid rgba(20, 36, 25, 0.08);
    }
    .dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        display: inline-block;
    }
    .floating-unit-card {
        min-width: 245px;
        background: rgba(255, 255, 255, 0.84);
        -webkit-backdrop-filter: blur(14px);
        backdrop-filter: blur(14px);
        border: 1px solid rgba(255, 255, 255, 0.92);
        border-radius: 18px;
        padding: 14px 18px;
        box-shadow: 0 12px 28px rgba(20, 36, 25, 0.12);
    }
    .floating-unit-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
    }
    .floating-unit-title {
        font-weight: 750;
        font-size: 0.95rem;
        color: #142419;
    }
    .pred-badge {
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 700;
    }
    .floating-row {
        display: flex;
        justify-content: space-between;
        font-size: 0.84rem;
        padding: 3px 0;
        color: #4A5D50;
    }
    .floating-row strong {
        color: #142419;
    }
    /* Kartu KPI vertikal (3 kartu sensor utama) */
    .kpi-grid-3 {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 12px;
    }
    .kpi-card {
        background: rgba(255, 255, 255, 0.88);
        -webkit-backdrop-filter: blur(12px);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.95);
        border-radius: 20px;
        padding: 16px;
        box-shadow: 0 8px 22px rgba(20, 36, 25, 0.05);
        height: 100%;
    }
    .icon-badge {
        width: 34px;
        height: 34px;
        border-radius: 10px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 1rem;
        margin-bottom: 12px;
    }
    .kpi-label {
        font-size: 0.82rem;
        color: #5C6B61;
        font-weight: 600;
        margin-bottom: 4px;
    }
    .kpi-value-row {
        display: flex;
        align-items: baseline;
        gap: 8px;
        flex-wrap: wrap;
        margin-bottom: 6px;
    }
    .kpi-value {
        font-size: 1.55rem;
        font-weight: 750;
        color: #142419;
        line-height: 1.1;
    }
    .kpi-status {
        font-size: 0.78rem;
        font-weight: 650;
        display: inline-flex;
        align-items: center;
        gap: 5px;
    }
    .kpi-desc {
        font-size: 0.78rem;
        color: #67766C;
        line-height: 1.35;
    }
    /* Kartu progress bar 2x2 di sisi kanan */
    .prog-grid-2x2 {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 12px;
        height: 100%;
    }
    .prog-card {
        background: rgba(255, 255, 255, 0.9);
        -webkit-backdrop-filter: blur(12px);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.95);
        border-radius: 18px;
        padding: 14px 16px;
        box-shadow: 0 8px 22px rgba(20, 36, 25, 0.05);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .prog-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        margin-bottom: 10px;
    }
    .prog-left {
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .prog-left .icon-badge {
        margin-bottom: 0;
        flex-shrink: 0;
    }
    .prog-title {
        font-size: 0.82rem;
        font-weight: 650;
        color: #26382C;
        line-height: 1.25;
    }
    .prog-val {
        font-size: 0.82rem;
        font-weight: 700;
        color: #142419;
        text-align: right;
        white-space: nowrap;
    }
    .prog-track {
        width: 100%;
        height: 7px;
        border-radius: 999px;
        background: #E8EFE5;
        overflow: hidden;
    }
    .prog-fill {
        height: 100%;
        border-radius: 999px;
        transition: width 0.35s ease;
    }
    .prog-sub {
        font-size: 0.72rem;
        color: #6B7B70;
        margin-top: 6px;
    }
    /* Pill status aktuator */
    .act-pills {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 8px;
        margin-top: 6px;
    }
    .act-pill {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 7px 11px;
        border-radius: 12px;
        background: #F4F9F1;
        border: 1px solid rgba(20, 36, 25, 0.06);
        font-size: 0.8rem;
        font-weight: 600;
        color: #1D3023;
    }
    .act-on {
        background: #DCFCE7;
        border-color: rgba(18, 148, 78, 0.25);
        color: #14532D;
    }
    @media (max-width: 900px) {
        .kpi-grid-3 { grid-template-columns: 1fr; }
        .prog-grid-2x2 { grid-template-columns: 1fr; }
    }
    </style>
    """)


def status_parameter(key, val):
    """Mengembalikan status per parameter sesuai target budidaya selada."""
    if val is None or pd.isna(val):
        return "-"
    if key == "suhu":
        return "Kritis" if val > 36 else ("Waspada" if val > 32 else "Optimal")
    if key == "hum":
        return "Kritis" if val > 78 else ("Waspada" if val > 68 else "Optimal")
    if key == "jarak":
        return "Air_Kurang" if val >= JARAK_AIR_KURANG else ("Waspada" if val > 175 else "Optimal")
    if key == "ph":
        if val < PH_MIN_IDEAL or val > PH_MAX_IDEAL:
            return "Perlu_Koreksi_pH"
        return "Optimal"
    if key == "ppm":
        if val < PPM_BATAS_DOSING:
            return "Perlu_Nutrisi"
        if val > 840:
            return "Waspada"
        return "Optimal"
    return "Optimal"


def deskripsi_sensor(key, status_p):
    """Pesan ringkas yang mudah dipahami pengguna untuk setiap kartu sensor."""
    if status_p == "Optimal":
        return {
            "suhu": "Ideal untuk pertumbuhan selada daun.",
            "hum": "Kelembapan ruang tanam stabil.",
            "ph": "Dalam rentang ideal 5.5–6.2 untuk serapan hara.",
        }.get(key, "Kondisi parameter optimal.")
    if status_p in ("Waspada", "Perlu_Koreksi_pH"):
        return {
            "suhu": "Mulai hangat, jaga sirkulasi udara.",
            "hum": "Kelembapan meningkat, pantau aerasi.",
            "ph": "Di luar target 5.5–6.2; siapkan koreksi pH-/pH+.",
        }.get(key, "Perlu pemantauan berkala.")
    return {
        "suhu": "Suhu terlalu tinggi untuk selada.",
        "hum": "Terlalu lembap, risiko stres tanaman.",
        "ph": "pH jauh dari target 5.5–6.2.",
    }.get(key, "Kondisi butuh koreksi segera.")


def tentukan_aksi_ml(label, data):
    """Memetakan label hasil prediksi ML menjadi status pilot lamp & pompa (sama dengan predict_service.py)."""
    status = {
        "sirkulasi": 1,
        "ab_a": 0,
        "ab_b": 0,
        "ph_down": 0,
        "ph_up": 0,
        "refill": 0,
        "pilot_hijau": 0,
        "pilot_kuning": 0,
        "pilot_merah": 0,
    }
    dosing_triggered = False
    alasan = "kondisi optimal -- tidak ada dosing"

    if label == "Optimal":
        status["pilot_hijau"] = 1
    elif label == "Perlu_Nutrisi":
        status["pilot_kuning"] = 1
        status["ab_a"] = 1
        status["ab_b"] = 1
        dosing_triggered = True
        alasan = "pulsa AB Mix A & B dipicu"
    elif label == "Perlu_Koreksi_pH":
        status["pilot_kuning"] = 1
        ph_val = data.get("ph")
        if ph_val is not None and float(ph_val) < PH_TARGET_TENGAH:
            status["ph_up"] = 1
            alasan = "pulsa pH+ dipicu"
        else:
            status["ph_down"] = 1
            alasan = "pulsa pH- dipicu"
        dosing_triggered = True
    elif label == "Air_Kurang":
        status["pilot_merah"] = 1
        status["sirkulasi"] = 0
        status["refill"] = 1
        dosing_triggered = True
        alasan = "pulsa refill air baku dipicu"
    else:
        status["pilot_kuning"] = 1
        alasan = f"status {label}"

    return status, dosing_triggered, alasan


@st.cache_resource
def load_local_model(path_str):
    """Memuat model RandomForest dari file .pkl bila tersedia."""
    if joblib is None or not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    return joblib.load(p)


def find_model_bundle(uploaded_file=None):
    """Mencari model dari file unggahan atau lokasi default proyek."""
    if uploaded_file is not None and joblib is not None:
        try:
            uploaded_file.seek(0)
            return joblib.load(uploaded_file), f"Unggahan ({uploaded_file.name})"
        except Exception as exc:
            st.sidebar.error(f"Gagal membaca model unggahan: {exc}")
    for path in DEFAULT_MODEL_PATHS:
        if path.exists() and joblib is not None:
            try:
                return load_local_model(str(path)), f"Model lokal ({path.name})"
            except Exception:
                continue
    return None, None


def predict_with_bundle(sensor_data, bundle, source_name):
    """Menjalankan prediksi AI/ML dengan model terlatih (raw estimator atau dict), atau fallback 4 kelas."""
    if bundle is not None:
        if isinstance(bundle, dict) and "model" in bundle:
            model = bundle["model"]
            fitur = list(bundle.get("fitur", FITUR_KEYS))
            kelas_fallback = bundle.get("kelas", [])
        else:
            model = bundle
            fitur = list(getattr(model, "feature_names_in_", FITUR_KEYS))
            kelas_fallback = []
        X = pd.DataFrame([{k: sensor_data.get(k, 0.0) for k in fitur}])
        label = str(model.predict(X)[0])
        probs = {}
        if hasattr(model, "predict_proba"):
            proba_arr = model.predict_proba(X)[0]
            classes = [str(c) for c in getattr(model, "classes_", kelas_fallback)]
            probs = {c: float(p) for c, p in zip(classes, proba_arr)}
            confidence = float(max(proba_arr))
        else:
            confidence = 1.0
        return {
            "label": label,
            "confidence": round(confidence, 3),
            "probs": probs,
            "sumber": source_name,
        }

    jarak = sensor_data.get("jarak")
    ph = sensor_data.get("ph")
    ppm = sensor_data.get("ppm")
    if jarak is not None and float(jarak) >= JARAK_AIR_KURANG:
        label = "Air_Kurang"
    elif ph is not None and (float(ph) < PH_MIN_IDEAL or float(ph) > PH_MAX_IDEAL):
        label = "Perlu_Koreksi_pH"
    elif ppm is not None and float(ppm) < PPM_BATAS_DOSING:
        label = "Perlu_Nutrisi"
    else:
        label = "Optimal"
    return {
        "label": label,
        "confidence": 0.90,
        "probs": {label: 0.90},
        "sumber": "Fallback aturan 4 kelas (hydroponics_model.pkl belum tersedia)",
    }


@st.cache_resource
def mulai_mqtt(host, port, sensor_topic, control_topic):
    """Membuka koneksi MQTT (QoS 0 sensor, QoS 1 kontrol) per konfigurasi agar aman multi-pengguna."""
    S = State()
    cid = "dash_" + uuid.uuid4().hex[:8]
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
    except AttributeError:
        client = mqtt.Client(client_id=cid)

    def on_connect(c, u, f, rc, p=None):
        with S.lock:
            S.mqtt_ok = True
        c.subscribe(sensor_topic, qos=0)
        c.subscribe(control_topic, qos=1)

    def on_disconnect(c, u, *a):
        with S.lock:
            S.mqtt_ok = False

    def on_message(c, u, msg):
        payload = msg.payload.decode(errors="ignore").strip()
        try:
            if msg.topic == sensor_topic:
                d = json.loads(payload)
                with S.lock:
                    S.last = d
                    S.last_ts = time.time()
                    pred = S.pred or {}
                    S.hist.append({
                        "ts": datetime.now(),
                        **d,
                        "pred_label": pred.get("label", "Belum diprediksi"),
                        "pred_confidence": pred.get("confidence"),
                        "dosing_alasan": pred.get("dosing_alasan", "-"),
                        "sumber": "MQTT (QoS 0)",
                    })
            elif msg.topic == control_topic:
                pred = json.loads(payload)
                with S.lock:
                    S.pred = pred
                    if pred.get("dosing_triggered"):
                        S.dosing_count += 1
                    if S.hist:
                        S.hist[-1]["pred_label"] = pred.get("label", "Belum diprediksi")
                        S.hist[-1]["pred_confidence"] = pred.get("confidence")
                        S.hist[-1]["dosing_alasan"] = pred.get("dosing_alasan", "-")
        except Exception:
            pass

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    try:
        client.connect_async(host, port, 60)
        client.loop_start()
    except Exception:
        with S.lock:
            S.mqtt_ok = False
    return S, client


def data_simulasi(bundle, source_name):
    """Menghasilkan data sensor simulasi 4 kelas operasional lalu memprediksinya dengan ML/fallback."""
    skenario = random.choice(KELAS_OP)
    base = {
        "Optimal": dict(suhu=27.0, hum=58.0, jarak=145.0, ph=5.9, ppm=700.0),
        "Perlu_Nutrisi": dict(suhu=28.0, hum=60.0, jarak=150.0, ph=5.8, ppm=460.0),
        "Perlu_Koreksi_pH": dict(
            suhu=28.5, hum=62.0, jarak=150.0, ph=random.choice([4.9, 6.9]), ppm=690.0
        ),
        "Air_Kurang": dict(suhu=29.0, hum=60.0, jarak=215.0, ph=5.9, ppm=680.0),
    }[skenario]
    d = {
        "suhu": round(base["suhu"] + random.uniform(-0.8, 0.8), 1),
        "hum": round(base["hum"] + random.uniform(-2.0, 2.0), 0),
        "jarak": round(base["jarak"] + random.uniform(-3.0, 3.0), 0),
        "ph": round(base["ph"] + random.uniform(-0.1, 0.1), 2),
        "ppm": round(base["ppm"] + random.uniform(-15.0, 15.0), 0),
    }

    pred_res = predict_with_bundle(d, bundle, source_name or "Simulasi")
    label = pred_res["label"]

    aksi, dosing_triggered, dosing_alasan = tentukan_aksi_ml(label, d)
    if dosing_triggered and random.random() >= 0.45:
        for k in ["ab_a", "ab_b", "ph_down", "ph_up", "refill"]:
            aksi[k] = 0
        dosing_triggered = False
        dosing_alasan = "cooldown (simulasi)"
    d.update(aksi)

    pred = {
        "label": label,
        "confidence": pred_res["confidence"],
        "probs": pred_res["probs"],
        "sumber": pred_res["sumber"],
        "dosing_triggered": dosing_triggered,
        "dosing_alasan": dosing_alasan,
    }
    return d, pred


def get_history_df(simulasi, S):
    """Mengambil DataFrame riwayat sesuai mode (Simulasi atau MQTT)."""
    if simulasi:
        rows = list(st.session_state.sim_hist)
    else:
        with S.lock:
            rows = list(S.hist)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if "ts" in df.columns:
        df["ts"] = pd.to_datetime(df["ts"])
    return df


def render_hero_banner(simulasi, mqtt_ok, d, pred, dev_id):
    """Merender hero banner isometrik dengan floating card ringkasan AI/ML."""
    hero_uri = load_hero_base64(str(HERO_IMAGE_PATH))
    bg_style = f"background-image: url('{hero_uri}');" if hero_uri else ""

    if simulasi:
        dot_color = "#EAB308"
        conn_text = f"Mode Simulasi Aktif · {html.escape(dev_id)}"
    elif mqtt_ok:
        dot_color = "#12944E"
        conn_text = f"MQTT Tersambung · {html.escape(dev_id)}"
    else:
        dot_color = "#DC2626"
        conn_text = f"Menunggu MQTT · {html.escape(dev_id)}"

    pred_label = pred["label"] if pred else "Menunggu"
    pred_conf = f"{pred['confidence'] * 100:.0f}%" if pred and pred.get("confidence") is not None else "-"
    badge_color = HEX_LABEL.get(pred_label, "#475569")
    badge_bg = BG_LABEL.get(pred_label, "#E2E8F0")

    suhu_txt = f"{d['suhu']:.1f}°C" if d and d.get("suhu") is not None else "-"
    ph_txt = f"{d['ph']:.2f}" if d and d.get("ph") is not None else "-"
    ppm_txt = f"{d['ppm']:.0f} ppm" if d and d.get("ppm") is not None else "-"

    mode_ctrl = st.session_state.get("control_mode", "AUTO")
    mode_badge = "🤖 Mode AUTO (ML)" if mode_ctrl == "AUTO" else "🛠️ Mode MANUAL (Operator)"
    mode_bg = "#E3F3E8" if mode_ctrl == "AUTO" else "#FEF3C7"
    mode_fg = "#12944E" if mode_ctrl == "AUTO" else "#B45309"

    render_html(f"""
    <div class="hero-shell" style="{bg_style}">
        <div class="hero-top-row">
            <div class="hero-greeting">
                <h2>Smart Hydroponics ML · Selada 🌱</h2>
                <p>Pemantauan sensor real-time, prediksi AI/ML, dan dosing nutrisi otomatis · Tim Bit&Byte</p>
                <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:10px;">
                    <span class="status-pill" style="margin-top:0;">
                        <span class="dot" style="background:{dot_color};"></span>
                        {conn_text}
                    </span>
                    <span class="status-pill" style="margin-top:0; background:{mode_bg}; color:{mode_fg};">
                        {mode_badge}
                    </span>
                </div>
            </div>
            <div class="floating-unit-card">
                <div class="floating-unit-head">
                    <span class="floating-unit-title">{html.escape(dev_id.upper())}</span>
                    <span class="pred-badge" style="color:{badge_color}; background:{badge_bg};">
                        {html.escape(pred_label)} · {pred_conf}
                    </span>
                </div>
                <div class="floating-row"><span>Suhu udara</span><strong>{suhu_txt}</strong></div>
                <div class="floating-row"><span>pH larutan</span><strong>{ph_txt}</strong></div>
                <div class="floating-row"><span>Nutrisi (PPM)</span><strong>{ppm_txt}</strong></div>
            </div>
        </div>
    </div>
    """)


def render_kpi_grid(d, pred, dosing_count):
    """Merender grid asimetris 3 kartu KPI sensor + 4 kartu progress bergaya referensi."""
    suhu = d.get("suhu")
    hum = d.get("hum")
    ph = d.get("ph")
    jarak = d.get("jarak")
    ppm = d.get("ppm")

    s_suhu = status_parameter("suhu", suhu)
    s_hum = status_parameter("hum", hum)
    s_ph = status_parameter("ph", ph)

    def kpi_card_html(icon, bg_icon, label, val_str, status_p, desc):
        c_status = HEX_LABEL.get(status_p, "#64748B")
        return f"""
        <div class="kpi-card">
            <div class="icon-badge" style="background:{bg_icon};">{icon}</div>
            <div class="kpi-label">{label}</div>
            <div class="kpi-value-row">
                <span class="kpi-value">{val_str}</span>
                <span class="kpi-status" style="color:{c_status};">
                    <span class="dot" style="background:{c_status};"></span>{status_p}
                </span>
            </div>
            <div class="kpi-desc">{desc}</div>
        </div>
        """

    left_cards = f"""
    <div class="kpi-grid-3">
        {kpi_card_html("🌡️", "#DCFCE7", "Suhu Udara", "-" if suhu is None else f"{suhu:.1f}°C", s_suhu, deskripsi_sensor("suhu", s_suhu))}
        {kpi_card_html("💧", "#E0F2FE", "Kelembapan", "-" if hum is None else f"{hum:.0f}%", s_hum, deskripsi_sensor("hum", s_hum))}
        {kpi_card_html("🧪", "#ECFDF5", "pH Larutan", "-" if ph is None else f"{ph:.2f}", s_ph, deskripsi_sensor("ph", s_ph))}
    </div>
    """

    # Hitung persentase progress bar untuk 4 kartu kanan (2x2)
    air_pct = max(5, min(100, int(((260 - jarak) / 160) * 100))) if jarak is not None else 0
    air_val = f"{jarak:.0f} cm" if jarak is not None else "-"
    air_status = status_parameter("jarak", jarak)

    ppm_pct = max(5, min(100, int((ppm / 1000) * 100))) if ppm is not None else 0
    ppm_val = f"{ppm:.0f} ppm" if ppm is not None else "-"
    ppm_status = status_parameter("ppm", ppm)

    dosing_pct = max(6, min(100, int((dosing_count / MAX_DOSES_PER_HOUR) * 100))) if dosing_count > 0 else 6
    dosing_alasan = html.escape(str(pred.get("dosing_alasan", "-"))) if pred else "menunggu data"

    conf_pct = int(round((pred.get("confidence", 0) or 0) * 100)) if pred else 0
    pred_lbl = html.escape(str(pred.get("label", "Menunggu"))) if pred else "Menunggu"
    pred_color = HEX_LABEL.get(pred.get("label") if pred else "", "#EA580C")

    right_cards = f"""
    <div class="prog-grid-2x2">
        <div class="prog-card">
            <div class="prog-top">
                <div class="prog-left">
                    <div class="icon-badge" style="background:#DBEAFE;">🌊</div>
                    <div class="prog-title">Level Air Tandon</div>
                </div>
                <div class="prog-val">{air_val}</div>
            </div>
            <div class="prog-track"><div class="prog-fill" style="width:{air_pct}%; background:#2563EB;"></div></div>
            <div class="prog-sub">Status air: {air_status} (kurang ≥ {JARAK_AIR_KURANG} cm)</div>
        </div>
        <div class="prog-card">
            <div class="prog-top">
                <div class="prog-left">
                    <div class="icon-badge" style="background:#F3E8FF;">🌿</div>
                    <div class="prog-title">Konsentrasi PPM</div>
                </div>
                <div class="prog-val">{ppm_val}</div>
            </div>
            <div class="prog-track"><div class="prog-fill" style="width:{ppm_pct}%; background:#9333EA;"></div></div>
            <div class="prog-sub">Target ideal 560–840 ppm ({ppm_status})</div>
        </div>
        <div class="prog-card">
            <div class="prog-top">
                <div class="prog-left">
                    <div class="icon-badge" style="background:#FCE7F3;">💉</div>
                    <div class="prog-title">Dosing Nutrisi</div>
                </div>
                <div class="prog-val">{dosing_count} / {MAX_DOSES_PER_HOUR}</div>
            </div>
            <div class="prog-track"><div class="prog-fill" style="width:{dosing_pct}%; background:#DB2777;"></div></div>
            <div class="prog-sub">{dosing_alasan}</div>
        </div>
        <div class="prog-card">
            <div class="prog-top">
                <div class="prog-left">
                    <div class="icon-badge" style="background:#FFEDD5;">🤖</div>
                    <div class="prog-title">Prediksi AI/ML</div>
                </div>
                <div class="prog-val">{pred_lbl} · {conf_pct}%</div>
            </div>
            <div class="prog-track"><div class="prog-fill" style="width:{max(conf_pct, 5)}%; background:{pred_color};"></div></div>
            <div class="prog-sub">Keyakinan klasifikasi kondisi selada</div>
        </div>
    </div>
    """

    col_l, col_r = st.columns([1.15, 1.0], gap="medium")
    with col_l:
        render_html(left_cards)
    with col_r:
        render_html(right_cards)


def render_donut_system_card(d, pred):
    """Kartu kiri bawah: Donut gauge confidence AI/ML & status aktuator."""
    conf = int(round((pred.get("confidence", 0) or 0) * 100)) if pred else 0
    label = pred.get("label", "Menunggu") if pred else "Menunggu"
    color = HEX_LABEL.get(label, "#12944E")
    sumber = pred.get("sumber", "predict_service.py (MQTT)") if pred else "Menunggu telemetry"

    with st.container(border=True):
        st.markdown("**Kepercayaan Model & Aktuator**")
        st.caption(f"Sumber: {sumber}")

        c_ring, c_stat = st.columns([1.2, 0.9], vertical_alignment="center")
        with c_ring:
            fig_donut = go.Figure(
                go.Pie(
                    values=[max(conf, 1), max(100 - conf, 0)],
                    hole=0.72,
                    sort=False,
                    direction="clockwise",
                    textinfo="none",
                    hoverinfo="skip",
                    marker=dict(colors=[color, "#E5EDE2"]),
                )
            )
            fig_donut.update_layout(
                height=165,
                margin=dict(l=4, r=4, t=4, b=4),
                showlegend=False,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                annotations=[
                    dict(
                        text=f"<b>{conf}%</b>",
                        x=0.5,
                        y=0.5,
                        font=dict(size=24, color="#142419"),
                        showarrow=False,
                    )
                ],
            )
            st.plotly_chart(fig_donut, width="stretch", config={"displayModeBar": False})

        with c_stat:
            aktif_n = sum(1 for a in AKTUATOR if d.get(a["k"]) == 1)
            pilot_aktif = next(
                (f"{p['emoji']} {p['n']}" for p in PILOT_LAMPS if d.get(p["k"]) == 1),
                "⚪ Belum ada pilot aktif",
            )
            st.markdown(f":{WARNA_LABEL.get(label, 'gray')}[● **{label}**]")
            st.markdown(f"**{aktif_n}/{len(AKTUATOR)}** Aktuator ON")
            st.caption(f"Pilot Lamp: {pilot_aktif}")

        pills_html = '<div class="act-pills">'
        for a in AKTUATOR:
            is_on = d.get(a["k"]) == 1
            cls = "act-pill act-on" if is_on else "act-pill"
            badge = "🟢 ON" if is_on else "⚪ OFF"
            pills_html += f'<div class="{cls}"><span>{a["n"]}</span><span>{badge}</span></div>'
        pills_html += "</div>"
        render_html(pills_html)


def grafik_sensor(df, metrik, menit):
    """Render grafik tren sensor bergaya bersih dengan Plotly."""
    if df.empty:
        st.info("Grafik terisi setelah data sensor masuk.")
        return

    batas_waktu = datetime.now() - pd.Timedelta(minutes=menit)
    df_win = df[df["ts"] >= batas_waktu].copy()
    if df_win.empty:
        df_win = df.tail(50).copy()

    fig = go.Figure()
    if metrik == "Semua (Normalisasi)":
        palette = {
            "suhu": "#0EA5E9",
            "hum": "#12944E",
            "jarak": "#6366F1",
            "ph": "#F59E0B",
            "ppm": "#EC4899",
        }
        for f in FITUR:
            k = f["k"]
            if k in df_win.columns and df_win[k].notna().any():
                s = pd.to_numeric(df_win[k], errors="coerce")
                span = s.max() - s.min()
                norm = ((s - s.min()) / span * 100) if span and span > 0 else s * 0 + 50
                fig.add_trace(
                    go.Scatter(
                        x=df_win["ts"],
                        y=norm.round(1),
                        mode="lines",
                        name=f"{f['n']} (norm %)",
                        line=dict(color=palette.get(k, "#12944E"), width=2.2),
                    )
                )
        yaxis_title = "Skala Normalisasi (0–100%)"
    elif metrik in df_win.columns:
        meta = next(f for f in FITUR if f["k"] == metrik)
        fig.add_trace(
            go.Scatter(
                x=df_win["ts"],
                y=df_win[metrik],
                mode="lines+markers",
                name=meta["n"],
                line=dict(color="#12944E", width=2.5),
                marker=dict(size=5, color="#0EA5E9"),
                fill="tozeroy",
                fillcolor="rgba(18, 148, 78, 0.08)",
            )
        )
        if metrik == "suhu":
            fig.add_hline(y=32, line_dash="dash", line_color="#EA580C", annotation_text="Waspada (>32°C)")
            fig.add_hline(y=36, line_dash="dash", line_color="#DC2626", annotation_text="Kritis (>36°C)")
        elif metrik == "hum":
            fig.add_hline(y=65, line_dash="dash", line_color="#EA580C", annotation_text="Waspada (>65%)")
            fig.add_hline(y=78, line_dash="dash", line_color="#DC2626", annotation_text="Kritis (>78%)")
        elif metrik == "jarak":
            fig.add_hline(y=JARAK_AIR_KURANG, line_dash="dash", line_color="#DC2626", annotation_text=f"Air Kurang (>={JARAK_AIR_KURANG}cm)")
        elif metrik == "ph":
            fig.add_hrect(y0=PH_MIN_IDEAL, y1=PH_MAX_IDEAL, fillcolor="#12944E", opacity=0.08, line_width=0, annotation_text="pH Ideal (5.5–6.2)")
        elif metrik == "ppm":
            fig.add_hrect(y0=560, y1=840, fillcolor="#12944E", opacity=0.08, line_width=0, annotation_text="PPM Ideal")
            fig.add_hline(y=PPM_BATAS_DOSING, line_dash="dot", line_color="#9333EA", annotation_text="Perlu Nutrisi (<560)")
        yaxis_title = f"{meta['n']} ({meta['u']})" if meta["u"] else meta["n"]
    else:
        st.info("Parameter belum tersedia di data masuk.")
        return

    fig.update_layout(
        height=255,
        margin=dict(l=8, r=8, t=28, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        yaxis_title=yaxis_title,
        xaxis_title=None,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(showgrid=False),
        yaxis=dict(gridcolor="rgba(20, 36, 25, 0.08)"),
    )
    st.plotly_chart(fig, width="stretch")


def render_tabel_sensor(df, key_prefix="tbl", max_rows=None):
    """Render tabel data sensor beserta hasil prediksi AI/ML."""
    if df.empty:
        st.info("Belum ada data untuk ditampilkan di tabel.")
        return

    df_view = df.sort_values("ts", ascending=False).copy()
    if max_rows is not None:
        df_view = df_view.head(max_rows)

    kolom_tampil = [
        c for c in [
            "ts", "suhu", "hum", "jarak", "ph", "ppm",
            "pred_label", "pred_confidence",
            "sirkulasi", "ab_a", "ab_b", "ph_down", "ph_up", "refill",
            "dosing_alasan", "sumber",
        ] if c in df_view.columns
    ]
    df_view = df_view[kolom_tampil]
    if "ts" in df_view.columns:
        df_view["ts"] = pd.to_datetime(df_view["ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    if "pred_confidence" in df_view.columns:
        df_view["pred_confidence"] = df_view["pred_confidence"].apply(
            lambda v: f"{v * 100:.1f}%" if pd.notna(v) else "-"
        )
    for ak in ["sirkulasi", "ab_a", "ab_b", "ph_down", "ph_up", "refill"]:
        if ak in df_view.columns:
            df_view[ak] = df_view[ak].apply(lambda v: "ON" if v == 1 else "OFF")

    rename_map = {
        "ts": "Waktu",
        "suhu": "Suhu (°C)",
        "hum": "Kelembapan (%)",
        "jarak": "Jarak Air (cm)",
        "ph": "pH",
        "ppm": "PPM",
        "pred_label": "Prediksi AI/ML",
        "pred_confidence": "Confidence",
        "sirkulasi": "Sirkulasi AC",
        "ab_a": "AB Mix A",
        "ab_b": "AB Mix B",
        "ph_down": "pH-",
        "ph_up": "pH+",
        "refill": "Refill",
        "dosing_alasan": "Aksi / Alasan",
        "sumber": "Sumber",
    }
    st.dataframe(
        df_view.rename(columns=rename_map),
        width="stretch",
        hide_index=True,
        key=f"{key_prefix}_df",
    )


def render_export_buttons(df, prefix="hidroponik_data", key_prefix="exp"):
    """Tombol export data ke format CSV dan JSON."""
    if df.empty:
        return
    df_export = df.copy()
    if "ts" in df_export.columns:
        df_export["ts"] = pd.to_datetime(df_export["ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    c1, c2 = st.columns(2)
    with c1:
        csv_bytes = df_export.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Export CSV",
            data=csv_bytes,
            file_name=f"{prefix}_{stamp}.csv",
            mime="text/csv",
            width="stretch",
            key=f"{key_prefix}_csv",
        )
    with c2:
        json_bytes = df_export.to_json(orient="records", indent=2, force_ascii=False).encode("utf-8")
        st.download_button(
            label="⬇️ Export JSON",
            data=json_bytes,
            file_name=f"{prefix}_{stamp}.json",
            mime="application/json",
            width="stretch",
            key=f"{key_prefix}_json",
        )


def kirim_perintah_manual(client, mqtt_ok, simulasi, payload_dict, deskripsi):
    """Mengirim perintah kontrol manual (QoS 1) atau memperbarui state simulasi lokal."""
    st.session_state.manual_actuators.update({
        k: (1 if v in ("ON", "PULSE", 1) else 0)
        for k, v in payload_dict.items()
        if k in st.session_state.manual_actuators
    })
    if payload_dict.get("stop_all") == "ON":
        for k in ["ab_a", "ab_b", "ph_down", "ph_up", "refill"]:
            st.session_state.manual_actuators[k] = 0

    full_payload = {
        "mode": st.session_state.control_mode,
        "origin": "manual",
        **payload_dict,
    }
    terkirim_mqtt = False
    if not simulasi and mqtt_ok and client is not None:
        try:
            client.publish(
                st.session_state.mqtt_control_topic,
                json.dumps(full_payload),
                qos=1,
            )
            terkirim_mqtt = True
        except Exception:
            terkirim_mqtt = False

    st.session_state.manual_cmd_log.append({
        "Waktu": datetime.now().strftime("%H:%M:%S"),
        "Mode": st.session_state.control_mode,
        "Aksi": deskripsi,
        "Kirim": "MQTT QoS 1" if terkirim_mqtt else ("Simulasi Lokal" if simulasi else "Lokal (MQTT belum siap)"),
    })


def render_manual_control_panel(client, mqtt_ok, simulasi):
    """Panel kontrol manual operator saat mode MANUAL aktif."""
    ma = st.session_state.manual_actuators
    with st.container(border=True):
        h1, h2 = st.columns([2.2, 1.0], vertical_alignment="center")
        with h1:
            st.subheader("🛠️ Panel Kontrol Manual Operator")
            st.caption(
                "Mode MANUAL aktif — prediksi model ML tetap dipantau, namun seluruh pompa & pilot lamp "
                "mengikuti perintah langsung operator (tetap dibatasi hard-cap pulsa pengaman 3–5 detik di ESP32)."
            )
        with h2:
            if st.button("🤖 Kembalikan ke Mode AUTO (ML)", type="primary", width="stretch", key="btn_back_auto"):
                st.session_state.control_mode = "AUTO"
                st.session_state.radio_control_mode = "AUTO"
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"mode": "AUTO"}, "Switch ke Mode AUTO (ML)")
                st.rerun()

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            sirk_is_on = ma.get("sirkulasi", 1) == 1
            lbl_sirk = "⚪ Matikan Sirkulasi AC" if sirk_is_on else "🟢 Nyalakan Sirkulasi AC"
            if st.button(lbl_sirk, width="stretch", key="man_sirk"):
                nxt = "OFF" if sirk_is_on else "ON"
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"sirkulasi": nxt}, f"Pompa Sirkulasi AC -> {nxt}")
                st.rerun()
        with c2:
            if st.button("💧 Pulsa AB Mix A (3 dtk)", width="stretch", key="man_aba"):
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"ab_a": "PULSE"}, "Pulsa Nutrisi AB Mix A")
                st.toast("Pulsa AB Mix A dipicu!")
        with c3:
            if st.button("💧 Pulsa AB Mix B (3 dtk)", width="stretch", key="man_abb"):
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"ab_b": "PULSE"}, "Pulsa Nutrisi AB Mix B")
                st.toast("Pulsa AB Mix B dipicu!")
        with c4:
            if st.button("💧 Pulsa AB Mix A + B", width="stretch", key="man_abab"):
                kirim_perintah_manual(
                    client, mqtt_ok, simulasi,
                    {"ab_a": "PULSE", "ab_b": "PULSE"},
                    "Pulsa Nutrisi AB Mix A & B",
                )
                st.toast("Pulsa AB Mix A & B dipicu!")

        c5, c6, c7, c8 = st.columns(4)
        with c5:
            if st.button("🧪 Pulsa pH Down (pH-)", width="stretch", key="man_phd"):
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"ph_down": "PULSE"}, "Pulsa Koreksi pH-")
                st.toast("Pulsa pH Down dipicu!")
        with c6:
            if st.button("🧪 Pulsa pH Up (pH+)", width="stretch", key="man_phu"):
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"ph_up": "PULSE"}, "Pulsa Koreksi pH+")
                st.toast("Pulsa pH Up dipicu!")
        with c7:
            if st.button("🌊 Pulsa Refill Air (5 dtk)", width="stretch", key="man_ref"):
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"refill": "PULSE"}, "Pulsa Refill Air Baku")
                st.toast("Pulsa Refill Air dipicu!")
        with c8:
            if st.button("🛑 Stop Semua Pulsa", type="primary", width="stretch", key="man_stop"):
                kirim_perintah_manual(client, mqtt_ok, simulasi, {"stop_all": "ON"}, "Emergency Stop Semua Pulsa")
                st.warning("Perintah hentikan semua pulsa dikirim.")

        p1, p2, p3, p4 = st.columns([1, 1, 1, 1.5], vertical_alignment="center")
        if p1.button("🟢 Pilot Hijau", width="stretch", key="man_ph"):
            kirim_perintah_manual(
                client, mqtt_ok, simulasi,
                {"pilot_hijau": "ON", "pilot_kuning": "OFF", "pilot_merah": "OFF"},
                "Pilot Lamp -> Hijau",
            )
            st.rerun()
        if p2.button("🟡 Pilot Kuning", width="stretch", key="man_pk"):
            kirim_perintah_manual(
                client, mqtt_ok, simulasi,
                {"pilot_hijau": "OFF", "pilot_kuning": "ON", "pilot_merah": "OFF"},
                "Pilot Lamp -> Kuning",
            )
            st.rerun()
        if p3.button("🔴 Pilot Merah", width="stretch", key="man_pm"):
            kirim_perintah_manual(
                client, mqtt_ok, simulasi,
                {"pilot_hijau": "OFF", "pilot_kuning": "OFF", "pilot_merah": "ON"},
                "Pilot Lamp -> Merah",
            )
            st.rerun()
        with p4:
            if st.session_state.manual_cmd_log:
                last_log = st.session_state.manual_cmd_log[-1]
                st.caption(f"Log terakhir: **{last_log['Waktu']}** · {last_log['Aksi']} ({last_log['Kirim']})")

        if st.session_state.manual_cmd_log:
            with st.expander("📜 Riwayat Perintah Manual (Sesi Ini)", expanded=False):
                st.dataframe(
                    pd.DataFrame(reversed(st.session_state.manual_cmd_log[-10:])),
                    width="stretch",
                    hide_index=True,
                )


def render_live_section(simulasi, S, bundle, model_source, metrik, menit, client):
    """Merender tampilan utama bergaya referensi: Hero -> KPI Cards -> Manual Panel (jika MANUAL) -> Donut + Tren -> Tabel."""
    if simulasi:
        d, pred = data_simulasi(bundle, model_source)
        if st.session_state.control_mode == "MANUAL":
            d.update(st.session_state.manual_actuators)
            pred["dosing_alasan"] = "Mode MANUAL aktif -- kendali operator"
        row = {
            "ts": datetime.now(),
            **d,
            "pred_label": pred["label"],
            "pred_confidence": pred["confidence"],
            "dosing_alasan": pred["dosing_alasan"],
            "sumber": f"Simulasi ({st.session_state.control_mode})",
        }
        st.session_state.sim_hist.append(row)
        if pred["dosing_triggered"] and st.session_state.control_mode == "AUTO":
            st.session_state.sim_dosing_count += 1
        st.session_state.sim_last_pred = pred
        dosing_count = st.session_state.sim_dosing_count
        mqtt_ok = True
    else:
        with S.lock:
            d = dict(S.last) if S.last else None
            pred = dict(S.pred) if S.pred else None
            dosing_count = S.dosing_count
            mqtt_ok = S.mqtt_ok
        if d is not None and pred is None:
            local_res = predict_with_bundle(d, bundle, model_source or "Prediksi Lokal Dashboard")
            _, _, alasan = tentukan_aksi_ml(local_res["label"], d)
            pred = {
                "label": local_res["label"],
                "confidence": local_res["confidence"],
                "probs": local_res["probs"],
                "sumber": local_res["sumber"],
                "dosing_triggered": False,
                "dosing_alasan": alasan,
            }

    render_hero_banner(simulasi, mqtt_ok, d, pred, st.session_state.mqtt_dev)

    if st.session_state.control_mode == "MANUAL":
        render_manual_control_panel(client, mqtt_ok, simulasi)

    if d:
        render_kpi_grid(d, pred, dosing_count)

        st.write("")
        df = get_history_df(simulasi, S)
        col_donut, col_trend = st.columns([0.9, 1.8], gap="medium")
        with col_donut:
            render_donut_system_card(d, pred)
        with col_trend:
            with st.container(border=True):
                h_l, h_r = st.columns([1.3, 1.0])
                with h_l:
                    st.markdown("**Tren Data Sensor**")
                    st.caption(f"Menampilkan {menit} menit terakhir · {len(df)} titik data")
                with h_r:
                    st.caption("Ganti parameter & rentang di panel kontrol kiri.")
                grafik_sensor(df, metrik, menit)

        with st.container(border=True):
            t_l, t_r = st.columns([1.4, 1.0], vertical_alignment="center")
            with t_l:
                st.markdown("**Tabel Pembacaan Terbaru (10 Baris)**")
                st.caption("Data sensor real-time tergabung dengan hasil prediksi AI/ML dan aktuator.")
            with t_r:
                render_export_buttons(df, prefix="hidroponik_live", key_prefix="exp_live_quick")
            render_tabel_sensor(df, key_prefix="live_recent", max_rows=10)
    else:
        with st.container(border=True):
            st.info(
                "Menunggu telemetry masuk dari perangkat ESP32... "
                "Aktifkan **Mode Simulasi (tanpa hardware)** di sidebar untuk demo langsung, "
                "atau gunakan tab **Uji Prediksi AI/ML** untuk menguji input manual."
            )


@st.fragment(run_every=2)
def live_fragment_auto(simulasi, S, bundle, model_source, metrik, menit, client):
    render_live_section(simulasi, S, bundle, model_source, metrik, menit, client)


# ======================== UI UTAMA ========================
init_session_state()
inject_custom_css()

S, client = mulai_mqtt(
    st.session_state.mqtt_host,
    st.session_state.mqtt_port,
    st.session_state.mqtt_sensor_topic,
    st.session_state.mqtt_control_topic,
)

with st.sidebar:
    st.markdown("### 🌱 Bit&Byte AIoT")
    st.caption("Smart Hydroponics Control")

    st.markdown("**Navigasi**")
    nav_items = [
        ("monitoring", "🏠  Ringkasan & Monitoring"),
        ("uji_ml", "🤖  Uji Prediksi AI/ML"),
        ("tabel_export", "📊  Tabel Data & Export"),
        ("ai_assistant", "💬  AI Assistant (Gemini)"),
    ]
    for nav_id, nav_label in nav_items:
        is_active = st.session_state.active_menu == nav_id
        if st.button(
            nav_label,
            key=f"nav_{nav_id}",
            type="primary" if is_active else "secondary",
            width="stretch",
        ):
            st.session_state.active_menu = nav_id
            st.rerun()

    st.divider()
    st.markdown("**🎛️ Mode Kontrol Sistem**")
    if "radio_control_mode" not in st.session_state:
        st.session_state.radio_control_mode = st.session_state.control_mode
    mode_pilihan = st.radio(
        "Pilih mode operasi",
        ["AUTO", "MANUAL"],
        horizontal=True,
        format_func=lambda m: "🤖 AUTO (ML)" if m == "AUTO" else "🛠️ MANUAL",
        key="radio_control_mode",
    )
    if mode_pilihan != st.session_state.control_mode:
        st.session_state.control_mode = mode_pilihan
        with S.lock:
            _mqtt_ok = S.mqtt_ok
        kirim_perintah_manual(
            client,
            _mqtt_ok,
            st.session_state.get("toggle_simulasi", False),
            {"mode": mode_pilihan},
            f"Switch ke Mode {mode_pilihan}",
        )
        st.rerun()

    st.divider()
    simulasi = st.toggle("Mode Simulasi (tanpa hardware)", value=False, key="toggle_simulasi")
    auto_refresh = st.toggle("Auto-refresh live (2 detik)", value=True, key="toggle_auto_refresh")

    st.divider()
    st.markdown("**Tampilan Grafik Tren**")
    opsi_grafik = ["Semua (Normalisasi)"] + FITUR_KEYS
    metrik = st.selectbox(
        "Parameter grafik",
        opsi_grafik,
        format_func=lambda k: k if k == "Semua (Normalisasi)" else next(f["n"] for f in FITUR if f["k"] == k),
        key="trend_metric",
    )
    menit = st.radio(
        "Rentang waktu",
        [5, 15, 30, 60],
        horizontal=True,
        format_func=lambda m: f"{m}m",
        key="trend_minutes",
    )

    st.divider()
    with st.expander("🔌 Konfigurasi MQTT", expanded=False):
        with st.form("form_koneksi_mqtt"):
            host_in = st.text_input("Broker", value=st.session_state.mqtt_host)
            port_in = st.number_input(
                "Port", value=int(st.session_state.mqtt_port), min_value=1, max_value=65535, step=1
            )
            sensor_in = st.text_input("Topik Sensor (QoS 0)", value=st.session_state.mqtt_sensor_topic)
            ctrl_in = st.text_input("Topik Kontrol (QoS 1)", value=st.session_state.mqtt_control_topic)
            dev_in = st.text_input("ID perangkat", value=st.session_state.mqtt_dev)
            if st.form_submit_button("Terapkan Konfigurasi", width="stretch"):
                st.session_state.mqtt_host = host_in.strip() or "broker.hivemq.com"
                st.session_state.mqtt_port = int(port_in)
                st.session_state.mqtt_sensor_topic = sensor_in.strip() or "hidroponik/sensor/data"
                st.session_state.mqtt_control_topic = ctrl_in.strip() or "hidroponik/control/cmd"
                st.session_state.mqtt_dev = dev_in.strip() or "bitbyte_ml_uniku"
                st.success("Konfigurasi MQTT tersimpan di sesi ini.")

    with st.expander("🤖 Model AI/ML (.pkl)", expanded=False):
        uploaded_model = st.file_uploader("Unggah model .pkl (opsional)", type=["pkl"])
        bundle, model_source = find_model_bundle(uploaded_model)
        if bundle is not None:
            st.success(f"Aktif: {model_source}")
        else:
            st.info("Belum ada `hydroponics_model.pkl`. Memakai MQTT / fallback aturan.")

    if st.button("🗑️ Reset Riwayat Sesi", width="stretch"):
        st.session_state.sim_hist.clear()
        st.session_state.sim_dosing_count = 0
        st.session_state.manual_preds = []
        st.session_state.manual_cmd_log = []
        st.rerun()

# Baris aksi cepat di kanan atas (serasi dengan gaya pill referensi)
top_l, top_b1, top_b2 = st.columns([2.6, 0.85, 0.85], vertical_alignment="center")
with top_l:
    judul_halaman = {
        "monitoring": "Ringkasan & Pemantauan Real-Time",
        "uji_ml": "Uji Prediksi Model AI/ML (Input Form)",
        "tabel_export": "Tabel Riwayat Lengkap & Export Data",
        "ai_assistant": "AI Assistant Agronomi (Gemini)",
    }.get(st.session_state.active_menu, "Ringkasan")
    st.caption(f"🌱 Smart Hydroponics AIoT · **{judul_halaman}**")
with top_b1:
    if st.session_state.active_menu != "uji_ml":
        if st.button("🤖 Uji Prediksi ML", key="quick_uji_ml", width="stretch"):
            st.session_state.active_menu = "uji_ml"
            st.rerun()
    else:
        if st.button("🏠 Ke Monitoring", key="quick_home_1", width="stretch"):
            st.session_state.active_menu = "monitoring"
            st.rerun()
with top_b2:
    if st.session_state.active_menu != "tabel_export":
        if st.button("📊 Tabel & Export", key="quick_tabel", type="primary", width="stretch"):
            st.session_state.active_menu = "tabel_export"
            st.rerun()
    else:
        if st.button("🏠 Ke Monitoring", key="quick_home_2", type="primary", width="stretch"):
            st.session_state.active_menu = "monitoring"
            st.rerun()

if st.session_state.active_menu == "monitoring":
    if auto_refresh:
        live_fragment_auto(simulasi, S, bundle, model_source, metrik, menit, client)
    else:
        render_live_section(simulasi, S, bundle, model_source, metrik, menit, client)

elif st.session_state.active_menu == "uji_ml":
    with st.container(border=True):
        st.subheader("Simulasi Input Sensor & Prediksi Model AI/ML")
        st.caption(
            "Masukkan nilai parameter hidroponik di bawah untuk menguji prediksi model AI/ML, "
            "rekomendasi aktuator, dan status dosing. Semua hasil uji tersimpan di `session_state`."
        )

        with st.form("form_uji_prediksi"):
            c1, c2, c3 = st.columns(3)
            in_suhu = c1.number_input("Suhu (°C)", min_value=0.0, max_value=60.0, value=27.5, step=0.5)
            in_hum = c2.number_input("Kelembapan (%)", min_value=0.0, max_value=100.0, value=58.0, step=1.0)
            in_jarak = c3.number_input("Jarak air (cm)", min_value=0.0, max_value=400.0, value=150.0, step=1.0)

            c4, c5, c6 = st.columns(3)
            in_ph = c4.number_input("pH Larutan", min_value=0.0, max_value=14.0, value=6.0, step=0.1)
            in_ppm = c5.number_input("TDS / PPM", min_value=0.0, max_value=2000.0, value=700.0, step=10.0)
            in_catatan = c6.text_input("Catatan skenario (opsional)", value=st.session_state.catatan_sesi)

            simpan_ke_riwayat = st.checkbox("Tambahkan hasil uji ke riwayat tabel simulasi", value=True)
            submitted = st.form_submit_button("🔍 Jalankan Prediksi AI/ML", type="primary", width="stretch")

    if submitted:
        st.session_state.catatan_sesi = in_catatan
        sensor_input = {
            "suhu": float(in_suhu),
            "hum": float(in_hum),
            "jarak": float(in_jarak),
            "ph": float(in_ph),
            "ppm": float(in_ppm),
        }
        pred_res = predict_with_bundle(sensor_input, bundle, model_source)
        label = pred_res["label"]
        aksi, dosing_ok, dosing_alasan = tentukan_aksi_ml(label, sensor_input)

        record = {
            "ts": datetime.now(),
            **sensor_input,
            "pred_label": label,
            "pred_confidence": pred_res["confidence"],
            **aksi,
            "dosing_alasan": dosing_alasan,
            "catatan": in_catatan or "-",
            "sumber": f"Uji Form ({pred_res['sumber']})",
        }
        st.session_state.manual_preds.append(record)
        if simpan_ke_riwayat:
            st.session_state.sim_hist.append(record)

        with st.container(border=True):
            warna = WARNA_LABEL.get(label, "gray")
            st.markdown(
                f"### Hasil Prediksi: :{warna}[**{label}**] "
                f"(Confidence: **{pred_res['confidence'] * 100:.1f}%**)"
            )
            st.caption(f"Diprediksi menggunakan: {pred_res['sumber']} · {dosing_alasan}")

            pilot_aktif = next(
                (f"{p['emoji']} {p['n']}" for p in PILOT_LAMPS if aksi.get(p["k"]) == 1),
                "-",
            )
            r1, r2, r3, r4, r5, r6 = st.columns(6)
            r1.metric("Pilot Lamp", pilot_aktif.split(" ")[1] if " " in pilot_aktif else pilot_aktif)
            r2.metric("Sirkulasi AC", "ON" if aksi["sirkulasi"] else "OFF")
            r3.metric("AB Mix A & B", "PULSE" if aksi["ab_a"] else "OFF")
            r4.metric("Pompa pH-", "PULSE" if aksi["ph_down"] else "OFF")
            r5.metric("Pompa pH+", "PULSE" if aksi["ph_up"] else "OFF")
            r6.metric("Refill Air", "PULSE" if aksi["refill"] else "OFF")

            if pred_res.get("probs"):
                st.markdown("**Probabilitas Kelas:**")
                prob_df = pd.DataFrame(
                    [{"Kelas": k, "Probabilitas (%)": round(v * 100, 1)} for k, v in pred_res["probs"].items()]
                )
                st.dataframe(prob_df, width="stretch", hide_index=True)

    if st.session_state.manual_preds:
        with st.container(border=True):
            st.subheader("Riwayat Uji Input Form (Session State)")
            df_manual = pd.DataFrame(st.session_state.manual_preds)
            render_tabel_sensor(df_manual, key_prefix="manual_tbl")
            render_export_buttons(df_manual, prefix="uji_prediksi_manual", key_prefix="exp_manual")

elif st.session_state.active_menu == "tabel_export":
    with st.container(border=True):
        st.subheader("Tabel Riwayat Sensor & Hasil Prediksi Lengkap")
        sumber_tbl = st.radio(
            "Sumber data tabel",
            ["Sesuai Mode Aktif", "Riwayat Simulasi & Uji Form", "Riwayat MQTT Live"],
            horizontal=True,
            key="sumber_data_tabel",
        )
        if sumber_tbl == "Riwayat Simulasi & Uji Form":
            df_all = get_history_df(True, S)
        elif sumber_tbl == "Riwayat MQTT Live":
            df_all = get_history_df(False, S)
        else:
            df_all = get_history_df(simulasi, S)

        if df_all.empty:
            st.info(
                "Belum ada data riwayat. Aktifkan **Mode Simulasi**, kirim telemetry dari ESP32/MQTT, "
                "atau lakukan **Uji Prediksi AI/ML** dengan opsi simpan ke riwayat."
            )
        else:
            with st.form("form_filter_tabel"):
                fc1, fc2 = st.columns([3, 1])
                opsi_label = [*KELAS_OP, "Belum diprediksi"]
                selected_labels = fc1.multiselect(
                    "Filter berdasarkan label prediksi AI/ML",
                    options=opsi_label,
                    default=[lbl for lbl in st.session_state.filter_labels if lbl in opsi_label],
                )
                limit_rows = fc2.number_input(
                    "Maks. baris tampil",
                    min_value=10,
                    max_value=1500,
                    value=int(st.session_state.table_limit),
                    step=10,
                )
                if st.form_submit_button("Terapkan Filter"):
                    st.session_state.filter_labels = selected_labels
                    st.session_state.table_limit = int(limit_rows)

            df_filtered = df_all.copy()
            if "pred_label" in df_filtered.columns and st.session_state.filter_labels:
                df_filtered = df_filtered[df_filtered["pred_label"].isin(st.session_state.filter_labels)]

            m1, m2, m3 = st.columns(3)
            m1.metric("Total Data Tersimpan", len(df_all))
            m2.metric("Data Setelah Filter", len(df_filtered))
            if "pred_label" in df_filtered.columns and not df_filtered.empty:
                m3.metric("Kondisi Dominan", df_filtered["pred_label"].mode().iloc[0])

            render_tabel_sensor(df_filtered, key_prefix="full_tbl", max_rows=st.session_state.table_limit)

            st.subheader("Export Data")
            render_export_buttons(df_filtered, prefix="hidroponik_riwayat", key_prefix="exp_full")

            c_stat, c_dist = st.columns(2)
            with c_stat:
                st.markdown("**Ringkasan Statistik Sensor**")
                cols_num = [c for c in FITUR_KEYS if c in df_filtered.columns]
                if cols_num:
                    st.dataframe(df_filtered[cols_num].describe().round(2), width="stretch")
            with c_dist:
                st.markdown("**Distribusi Prediksi AI/ML**")
                if "pred_label" in df_filtered.columns and not df_filtered.empty:
                    counts = df_filtered["pred_label"].value_counts().reset_index()
                    counts.columns = ["Label", "Jumlah"]
                    fig_bar = px.bar(
                        counts,
                        x="Label",
                        y="Jumlah",
                        color="Label",
                        color_discrete_map=HEX_LABEL,
                        height=280,
                    )
                    fig_bar.update_layout(
                        margin=dict(l=10, r=10, t=10, b=10),
                        showlegend=False,
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                    )
                    st.plotly_chart(fig_bar, width="stretch")


elif st.session_state.active_menu == "ai_assistant":
    def bangun_konteks_ai():
        """Menyusun konteks faktual dari sensor aktual, prediksi ML, dan ringkasan historis."""
        df_ctx = get_history_df(simulasi, S)
        if not simulasi:
            with S.lock:
                d_cur = dict(S.last) if S.last else None
                p_cur = dict(S.pred) if S.pred else None
        else:
            d_cur = dict(st.session_state.sim_hist[-1]) if st.session_state.sim_hist else None
            p_cur = dict(st.session_state.sim_last_pred) if st.session_state.sim_last_pred else None

        baris = [
            "Sistem: Smart Hydroponics AIoT Selada (Target pH 5.5-6.2, TDS 560-840 PPM, Jarak air normal < 190 cm)."
        ]
        if d_cur:
            baris.append(
                f"Pembacaan sensor aktual: Suhu={d_cur.get('suhu')}°C, Kelembapan={d_cur.get('hum')}%, "
                f"Jarak Air={d_cur.get('jarak')} cm, pH={d_cur.get('ph')}, PPM={d_cur.get('ppm')}."
            )
        else:
            baris.append("Pembacaan sensor aktual: BELUM ADA DATA MASUK.")

        if p_cur:
            conf_v = p_cur.get("confidence")
            conf_str = f"{conf_v * 100:.1f}%" if conf_v is not None else "-"
            baris.append(
                f"Prediksi Model ML: Label={p_cur.get('label')}, Confidence={conf_str}, "
                f"Alasan/Aksi={p_cur.get('dosing_alasan', '-')}."
            )
        else:
            baris.append("Prediksi Model ML: BELUM TERSEDIA.")

        if not df_ctx.empty:
            ringkas = []
            for col in ["ph", "ppm", "jarak", "suhu"]:
                if col in df_ctx.columns and df_ctx[col].notna().any():
                    s = pd.to_numeric(df_ctx[col], errors="coerce").dropna()
                    if not s.empty:
                        ringkas.append(f"{col}(min={s.min():.2f}, avg={s.mean():.2f}, max={s.max():.2f})")
            dist = (
                df_ctx["pred_label"].value_counts().to_dict()
                if "pred_label" in df_ctx.columns
                else {}
            )
            baris.append(f"Ringkasan historis ({len(df_ctx)} data): {', '.join(ringkas)} | Distribusi label: {dist}")
        return "\n".join(baris)

    def panggil_gemini(pertanyaan, konteks, api_key):
        """Memanggil Gemini API (gemini-2.5-flash) dengan batas keamanan anti-halusinasi."""
        system_msg = (
            "Anda adalah AI Assistant agronomi untuk proyek Smart Hydroponics Selada (Bit&Byte). "
            "Jawab dalam Bahasa Indonesia yang jelas, ringkas, dan praktis. "
            "ATURAN WAJIB: Gunakan HANYA angka sensor, label prediksi ML, dan ringkasan historis dari "
            "KONTEKS AKTUAL di bawah. DILARANG mengarang angka sensor atau prediksi yang tidak ada di konteks. "
            "Jika data belum tersedia, sampaikan secara jujur.\n\n"
            f"KONTEKS AKTUAL:\n{konteks}"
        )
        if not api_key:
            return None, "GEMINI_API_KEY belum diisi (atur di .env / st.secrets atau masukkan di kolom kunci sementara)."
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        payload = {
            "system_instruction": {"parts": [{"text": system_msg}]},
            "contents": [{"role": "user", "parts": [{"text": pertanyaan}]}],
        }
        resp = requests.post(url, json=payload, timeout=20)
        if resp.status_code != 200:
            return None, f"Gemini API mengembalikan status {resp.status_code}: {resp.text[:200]}"
        data = resp.json()
        teks = data["candidates"][0]["content"]["parts"][0]["text"]
        return teks, None

    with st.container(border=True):
        st.subheader("💬 AI Assistant Agronomi (Gemini 2.5 Flash)")
        st.caption(
            "Tanyakan kondisi larutan nutrisi selada atau hasil prediksi ML dalam bahasa alami. "
            "Jika layanan Gemini/internet mati, sistem inti ML & aktuator tetap berjalan normal."
        )

        env_gemini_key = str(get_config("GEMINI_API_KEY", ""))
        if env_gemini_key:
            st.success("GEMINI_API_KEY terbaca dari `.env` / `st.secrets`.")
            temp_api_key = env_gemini_key
        else:
            temp_api_key = st.text_input(
                "GEMINI_API_KEY sementara (opsional, tidak disimpan ke file)",
                type="password",
                placeholder="Atau isi GEMINI_API_KEY di .env / st.secrets",
            )

        konteks_sekarang = bangun_konteks_ai()
        with st.expander("📋 Lihat Konteks Sensor & ML yang Dikirim ke Gemini", expanded=False):
            st.code(konteks_sekarang, language="text")

    with st.container(border=True):
        st.markdown("**Pertanyaan Cepat:**")
        qp1, qp2, qp3, qp4 = st.columns(4)
        quick_q = None
        if qp1.button("Analisis kondisi saat ini", width="stretch"):
            quick_q = "Bagaimana kondisi larutan hidroponik selada saat ini berdasarkan data sensor dan prediksi ML?"
        if qp2.button("Apakah aman dosing?", width="stretch"):
            quick_q = "Apakah aman melakukan dosing nutrisi atau koreksi pH sekarang? Jelaskan alasannya."
        if qp3.button("Ringkas tren historis", width="stretch"):
            quick_q = "Ringkas tren historis pH, PPM, dan jarak air tandon dari data yang tercatat."
        if qp4.button("🗑️ Bersihkan Chat", width="stretch"):
            st.session_state.ai_messages = []
            st.rerun()

        with st.form("form_ai_assistant", clear_on_submit=True):
            prompt_in = st.text_input(
                "Tulis pertanyaan Anda tentang kondisi hidroponik selada...",
                placeholder="Contoh: Kenapa statusnya Perlu_Nutrisi dan apa tindakan yang disarankan?",
            )
            kirim_ai = st.form_submit_button("Kirim Pertanyaan", type="primary", width="stretch")

        pertanyaan_final = quick_q or (prompt_in.strip() if kirim_ai and prompt_in.strip() else None)
        if pertanyaan_final:
            st.session_state.ai_messages.append({"role": "user", "content": pertanyaan_final})
            try:
                jawaban, err = panggil_gemini(pertanyaan_final, konteks_sekarang, temp_api_key)
            except Exception as exc:
                jawaban, err = None, f"Koneksi ke Gemini API gagal (offline/timeout): {exc}"

            if err:
                st.warning(f"⚠️ {err}")
                st.session_state.ai_messages.append({
                    "role": "assistant",
                    "content": f"⚠️ Layanan AI tidak tersedia saat ini ({err}). Sistem pemantauan & prediksi ML tetap berjalan normal.",
                })
            else:
                st.session_state.ai_messages.append({"role": "assistant", "content": jawaban})

        for msg in st.session_state.ai_messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
