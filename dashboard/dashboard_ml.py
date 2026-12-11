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
    page_title="Smart Hydroponics ML · Kangkung",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)

FITUR = [
    dict(k="suhu_air", n="Suhu Air", u="°C", d=1),
    dict(k="jarak", n="Jarak Air Tandon", u="cm", d=0),
]
FITUR_KEYS = [f["k"] for f in FITUR]

AKTUATOR = [
    dict(k="pompa_aquarium", n="Pompa Aquarium (Refill)"),
    dict(k="peristaltik_1", n="Peristaltik 1 (AB Mix A)"),
    dict(k="peristaltik_2", n="Peristaltik 2 (AB Mix B)"),
]

PILOT_LAMPS = [
    dict(k="pilot_hijau", n="Hijau (Optimal)", emoji="🟢"),
    dict(k="pilot_kuning", n="Kuning (Waspada/Suhu)", emoji="🟡"),
    dict(k="pilot_merah", n="Merah (Air Kurang)", emoji="🔴"),
]

KELAS_OP = ["Optimal", "Waspada_Air", "Suhu_Air_Abnormal", "Air_Kurang"]
WARNA_LABEL = {
    "Optimal": "green",
    "Waspada_Air": "orange",
    "Suhu_Air_Abnormal": "orange",
    "Air_Kurang": "red",
    "Normal": "green",
    "Waspada": "orange",
    "Kritis": "red",
}
HEX_LABEL = {
    "Optimal": "#12944E",
    "Waspada_Air": "#D97706",
    "Suhu_Air_Abnormal": "#EA580C",
    "Air_Kurang": "#DC2626",
    "Normal": "#12944E",
    "Waspada": "#EA580C",
    "Kritis": "#DC2626",
}
BG_LABEL = {
    "Optimal": "#DCFCE7",
    "Waspada_Air": "#FEF3C7",
    "Suhu_Air_Abnormal": "#FFEDD5",
    "Air_Kurang": "#FEE2E2",
    "Normal": "#DCFCE7",
    "Waspada": "#FFEDD5",
    "Kritis": "#FEE2E2",
}

SUHU_AIR_MIN = 20.0
SUHU_AIR_MAX = 30.0
TINGGI_TANDON_DEFAULT = 40.0
JARAK_AIR_WASPADA = 20.0
JARAK_AIR_KURANG = 25.0
MAX_DOSES_PER_HOUR = 12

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
        "hw_hist": deque(maxlen=500),
        "hw_dosing_count": 0,
        "hw_last_pred": None,
        "manual_preds": [],
        "filter_labels": [*KELAS_OP, "Belum diprediksi"],
        "table_limit": 100,
        "catatan_sesi": "",
        "trend_metric": "Semua (Normalisasi)",
        "trend_minutes": 15,
        "tinggi_tandon_cm": TINGGI_TANDON_DEFAULT,
        "batas_waspada_cm": JARAK_AIR_WASPADA,
        "batas_kurang_cm": JARAK_AIR_KURANG,
        "active_menu": "monitoring",
        "control_mode": "AUTO",
        "manual_actuators": {
            "pompa_aquarium": 0,
            "peristaltik_1": 0,
            "peristaltik_2": 0,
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


def hitung_persen_air(jarak, tinggi_tandon):
    """Mengubah jarak ultrasonik (cm) menjadi estimasi persen isi air tandon."""
    if jarak is None or pd.isna(jarak) or tinggi_tandon <= 0:
        return 0
    tinggi_air = max(0.0, float(tinggi_tandon) - float(jarak))
    return max(0, min(100, int(round((tinggi_air / float(tinggi_tandon)) * 100))))


def status_parameter(key, val):
    """Mengembalikan status per parameter sesuai target budidaya kangkung."""
    if val is None or pd.isna(val):
        return "-"
    batas_waspada = st.session_state.get("batas_waspada_cm", JARAK_AIR_WASPADA)
    batas_kurang = st.session_state.get("batas_kurang_cm", JARAK_AIR_KURANG)
    if key == "suhu_air":
        if val < SUHU_AIR_MIN or val > SUHU_AIR_MAX:
            return "Suhu_Air_Abnormal"
        if val > 28.5 or val < 21.0:
            return "Waspada"
        return "Optimal"
    if key == "jarak":
        if val >= batas_kurang:
            return "Air_Kurang"
        if val >= batas_waspada:
            return "Waspada_Air"
        return "Optimal"
    return "Optimal"


def deskripsi_sensor(key, status_p):
    """Pesan ringkas yang mudah dipahami pengguna untuk setiap kartu sensor."""
    if status_p == "Optimal":
        return {
            "suhu_air": "Suhu air ideal (20–30°C) untuk oksigen terlarut & akar kangkung.",
            "jarak": "Volume air tandon cukup dan aman untuk sirkulasi.",
        }.get(key, "Kondisi parameter optimal.")
    if status_p in ("Waspada", "Waspada_Air"):
        return {
            "suhu_air": "Suhu air mendekati batas toleransi, pantau berkala.",
            "jarak": "Permukaan air mulai turun; siapkan pengisian Pompa Aquarium.",
        }.get(key, "Perlu pemantauan berkala.")
    return {
        "suhu_air": "Suhu air di luar rentang ideal 20–30°C; tahan dosing nutrisi.",
        "jarak": "Air tandon kurang! Pompa Aquarium aktif mengisi tandon.",
    }.get(key, "Kondisi butuh koreksi segera.")


def tentukan_aksi_ml(label, data=None):
    """Memetakan label hasil prediksi ML menjadi status pilot lamp & 3 pompa (sama dengan predict_service.py)."""
    status = {
        "pompa_aquarium": 0,
        "peristaltik_1": 0,
        "peristaltik_2": 0,
        "pilot_hijau": 0,
        "pilot_kuning": 0,
        "pilot_merah": 0,
    }
    dosing_triggered = False
    alasan = "kondisi tandon optimal -- semua pompa standby"

    if label == "Optimal":
        status["pilot_hijau"] = 1
    elif label == "Waspada_Air":
        status["pilot_kuning"] = 1
        alasan = "air tandon mulai menyusut -- siaga pengisian"
    elif label == "Suhu_Air_Abnormal":
        status["pilot_kuning"] = 1
        alasan = "suhu air di luar rentang 20–30°C -- dosing ditahan"
    elif label == "Air_Kurang":
        status["pilot_merah"] = 1
        status["pompa_aquarium"] = 1
        dosing_triggered = True
        alasan = "pulsa Pompa Aquarium (refill air tandon) dipicu"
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
    suhu_air = sensor_data.get("suhu_air") if sensor_data.get("suhu_air") is not None else sensor_data.get("suhu")
    batas_waspada = st.session_state.get("batas_waspada_cm", JARAK_AIR_WASPADA)
    batas_kurang = st.session_state.get("batas_kurang_cm", JARAK_AIR_KURANG)
    if jarak is not None and float(jarak) >= batas_kurang:
        label = "Air_Kurang"
    elif suhu_air is not None and (float(suhu_air) < SUHU_AIR_MIN or float(suhu_air) > SUHU_AIR_MAX):
        label = "Suhu_Air_Abnormal"
    elif jarak is not None and float(jarak) >= batas_waspada:
        label = "Waspada_Air"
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
                if "suhu_air" not in d and "suhu" in d:
                    d["suhu_air"] = d["suhu"]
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


def data_mode_hardware(bundle, source_name):
    """Menghasilkan data sensor mode hardware 4 kelas operasional (suhu_air + jarak) lalu memprediksinya."""
    skenario = random.choice(KELAS_OP)
    base = {
        "Optimal": dict(suhu_air=25.5, jarak=12.0),
        "Waspada_Air": dict(suhu_air=26.0, jarak=22.0),
        "Suhu_Air_Abnormal": dict(suhu_air=random.choice([17.5, 32.0]), jarak=14.0),
        "Air_Kurang": dict(suhu_air=26.5, jarak=30.0),
    }[skenario]
    d = {
        "suhu_air": round(base["suhu_air"] + random.uniform(-0.8, 0.8), 1),
        "jarak": round(max(4.0, base["jarak"] + random.uniform(-1.5, 1.5)), 0),
    }

    pred_res = predict_with_bundle(d, bundle, source_name or "Mode Hardware")
    label = pred_res["label"]

    aksi, dosing_triggered, dosing_alasan = tentukan_aksi_ml(label, d)
    if label == "Optimal" and random.random() < 0.25:
        # Jalankan pulsa AB Mix pasca-refill menggunakan 2 pompa peristaltik
        aksi["peristaltik_1"] = 1
        aksi["peristaltik_2"] = 1
        dosing_triggered = True
        dosing_alasan = "pulsa Peristaltik 1 & 2 (AB Mix A/B) pasca-refill (mode hardware)"
    elif dosing_triggered and random.random() >= 0.65:
        for k in ["pompa_aquarium", "peristaltik_1", "peristaltik_2"]:
            aksi[k] = 0
        dosing_triggered = False
        dosing_alasan = "cooldown pompa (mode hardware)"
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


def get_history_df(mode_hardware, S):
    """Mengambil DataFrame riwayat sesuai mode (Mode Hardware atau MQTT)."""
    if mode_hardware:
        rows = list(st.session_state.hw_hist)
    else:
        with S.lock:
            rows = list(S.hist)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if "ts" in df.columns:
        df["ts"] = pd.to_datetime(df["ts"])
    return df


def render_hero_banner(mode_hardware, mqtt_ok, d, pred, dev_id):
    """Merender hero banner isometrik dengan floating card ringkasan AI/ML."""
    hero_uri = load_hero_base64(str(HERO_IMAGE_PATH))
    bg_style = f"background-image: url('{hero_uri}');" if hero_uri else ""

    if mode_hardware:
        dot_color = "#EAB308"
        conn_text = f"Mode Hardware Aktif · {html.escape(dev_id)}"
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

    suhu_val = d.get("suhu_air") if d and d.get("suhu_air") is not None else (d.get("suhu") if d else None)
    jarak_val = d.get("jarak") if d else None
    tinggi_tandon = st.session_state.get("tinggi_tandon_cm", TINGGI_TANDON_DEFAULT)
    level_pct = hitung_persen_air(jarak_val, tinggi_tandon) if jarak_val is not None else None

    suhu_txt = f"{suhu_val:.1f}°C" if suhu_val is not None else "-"
    jarak_txt = f"{jarak_val:.0f} cm" if jarak_val is not None else "-"
    level_txt = f"{level_pct}%" if level_pct is not None else "-"

    mode_ctrl = st.session_state.get("control_mode", "AUTO")
    mode_badge = "🤖 Mode AUTO (ML)" if mode_ctrl == "AUTO" else "🛠️ Mode MANUAL (Operator)"
    mode_bg = "#E3F3E8" if mode_ctrl == "AUTO" else "#FEF3C7"
    mode_fg = "#12944E" if mode_ctrl == "AUTO" else "#B45309"

    render_html(f"""
    <div class="hero-shell" style="{bg_style}">
        <div class="hero-top-row">
            <div class="hero-greeting">
                <h2>Smart Hydroponics ML · Kangkung 🌱</h2>
                <p>Pemantauan suhu air & level tandon real-time, prediksi AI/ML, dan kontrol pompa otomatis · Tim Bit&Byte</p>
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
                <div class="floating-row"><span>Suhu air (DS18B20)</span><strong>{suhu_txt}</strong></div>
                <div class="floating-row"><span>Jarak air (Ultrasonik)</span><strong>{jarak_txt}</strong></div>
                <div class="floating-row"><span>Isi air tandon</span><strong>{level_txt}</strong></div>
            </div>
        </div>
    </div>
    """)


def render_kpi_grid(d, pred, dosing_count):
    """Merender grid asimetris 3 kartu KPI sensor + 4 kartu progress."""
    suhu_air = d.get("suhu_air") if d.get("suhu_air") is not None else d.get("suhu")
    jarak = d.get("jarak")
    tinggi_tandon = st.session_state.get("tinggi_tandon_cm", TINGGI_TANDON_DEFAULT)
    batas_kurang = st.session_state.get("batas_kurang_cm", JARAK_AIR_KURANG)

    s_suhu = status_parameter("suhu_air", suhu_air)
    s_jarak = status_parameter("jarak", jarak)
    air_pct = hitung_persen_air(jarak, tinggi_tandon) if jarak is not None else 0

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
        {kpi_card_html("🌡️", "#DCFCE7", "Suhu Air Tandon", "-" if suhu_air is None else f"{suhu_air:.1f}°C", s_suhu, deskripsi_sensor("suhu_air", s_suhu))}
        {kpi_card_html("📏", "#E0F2FE", "Jarak Ultrasonik", "-" if jarak is None else f"{jarak:.0f} cm", s_jarak, deskripsi_sensor("jarak", s_jarak))}
        {kpi_card_html("💧", "#ECFDF5", "Kapasitas Air Tandon", "-" if jarak is None else f"{air_pct}%", s_jarak, f"Tinggi tandon referensi {tinggi_tandon:.0f} cm.")}
    </div>
    """

    air_val = f"{jarak:.0f} cm ({air_pct}%)" if jarak is not None else "-"
    suhu_pct = max(5, min(100, int(((suhu_air - 10) / 30) * 100))) if suhu_air is not None else 0
    suhu_val = f"{suhu_air:.1f} °C" if suhu_air is not None else "-"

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
            <div class="prog-track"><div class="prog-fill" style="width:{max(air_pct, 5)}%; background:#2563EB;"></div></div>
            <div class="prog-sub">Status: {s_jarak} (Pompa Aquarium isi jika ≥ {batas_kurang:.0f} cm)</div>
        </div>
        <div class="prog-card">
            <div class="prog-top">
                <div class="prog-left">
                    <div class="icon-badge" style="background:#E0F2FE;">🌡️</div>
                    <div class="prog-title">Kestabilan Suhu Air</div>
                </div>
                <div class="prog-val">{suhu_val}</div>
            </div>
            <div class="prog-track"><div class="prog-fill" style="width:{suhu_pct}%; background:#0EA5E9;"></div></div>
            <div class="prog-sub">Target ideal {SUHU_AIR_MIN:.0f}–{SUHU_AIR_MAX:.0f}°C ({s_suhu})</div>
        </div>
        <div class="prog-card">
            <div class="prog-top">
                <div class="prog-left">
                    <div class="icon-badge" style="background:#FCE7F3;">💉</div>
                    <div class="prog-title">Aktivitas Pompa</div>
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
            <div class="prog-sub">Keyakinan klasifikasi kondisi tandon</div>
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
            "suhu_air": "#0EA5E9",
            "jarak": "#6366F1",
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
        if metrik == "suhu_air":
            fig.add_hrect(y0=SUHU_AIR_MIN, y1=SUHU_AIR_MAX, fillcolor="#12944E", opacity=0.08, line_width=0, annotation_text="Suhu Air Ideal (20–30°C)")
            fig.add_hline(y=SUHU_AIR_MAX, line_dash="dash", line_color="#DC2626", annotation_text=f"Batas Panas (>{SUHU_AIR_MAX:.0f}°C)")
        elif metrik == "jarak":
            batas_waspada = st.session_state.get("batas_waspada_cm", JARAK_AIR_WASPADA)
            batas_kurang = st.session_state.get("batas_kurang_cm", JARAK_AIR_KURANG)
            fig.add_hline(y=batas_waspada, line_dash="dot", line_color="#D97706", annotation_text=f"Waspada (>={batas_waspada:.0f}cm)")
            fig.add_hline(y=batas_kurang, line_dash="dash", line_color="#DC2626", annotation_text=f"Air Kurang (>={batas_kurang:.0f}cm)")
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
            "ts", "suhu_air", "jarak",
            "pred_label", "pred_confidence",
            "pompa_aquarium", "peristaltik_1", "peristaltik_2",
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
    for ak in ["pompa_aquarium", "peristaltik_1", "peristaltik_2"]:
        if ak in df_view.columns:
            df_view[ak] = df_view[ak].apply(lambda v: "ON" if v == 1 else "OFF")

    rename_map = {
        "ts": "Waktu",
        "suhu_air": "Suhu Air (°C)",
        "jarak": "Jarak Air (cm)",
        "pred_label": "Prediksi AI/ML",
        "pred_confidence": "Confidence",
        "pompa_aquarium": "Pompa Aquarium",
        "peristaltik_1": "Peristaltik 1 (A)",
        "peristaltik_2": "Peristaltik 2 (B)",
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


def kirim_perintah_manual(client, mqtt_ok, mode_hardware, payload_dict, deskripsi):
    """Mengirim perintah kontrol manual (QoS 1) atau memperbarui state mode hardware lokal."""
    st.session_state.manual_actuators.update({
        k: (1 if v in ("ON", "PULSE", 1) else 0)
        for k, v in payload_dict.items()
        if k in st.session_state.manual_actuators
    })
    if payload_dict.get("stop_all") == "ON":
        for k in ["pompa_aquarium", "peristaltik_1", "peristaltik_2"]:
            st.session_state.manual_actuators[k] = 0

    full_payload = {
        "mode": st.session_state.control_mode,
        "origin": "manual",
        **payload_dict,
    }
    terkirim_mqtt = False
    if not mode_hardware and mqtt_ok and client is not None:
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
        "Kirim": "MQTT QoS 1" if terkirim_mqtt else ("Mode Hardware Lokal" if mode_hardware else "Lokal (MQTT belum siap)"),
    })


def render_manual_control_panel(client, mqtt_ok, mode_hardware):
    """Panel kontrol manual operator untuk 1 Pompa Aquarium & 2 Pompa Peristaltik."""
    ma = st.session_state.manual_actuators
    with st.container(border=True):
        h1, h2 = st.columns([2.2, 1.0], vertical_alignment="center")
        with h1:
            st.subheader("🛠️ Panel Kontrol Manual Operator")
            st.caption(
                "Mode MANUAL aktif — prediksi model ML tetap dipantau, namun seluruh pompa & pilot lamp "
                "mengikuti perintah langsung operator (tetap dilindungi cutoff anti-meluap & hard-cap pulsa di ESP32)."
            )
        with h2:
            if st.button("🤖 Kembalikan ke Mode AUTO (ML)", type="primary", width="stretch", key="btn_back_auto"):
                st.session_state.control_mode = "AUTO"
                st.session_state.radio_control_mode = "AUTO"
                kirim_perintah_manual(client, mqtt_ok, mode_hardware, {"mode": "AUTO"}, "Switch ke Mode AUTO (ML)")
                st.rerun()

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            if st.button("🌊 Pulsa Pompa Aquarium (5 dtk)", width="stretch", key="man_aq_pulse"):
                kirim_perintah_manual(client, mqtt_ok, mode_hardware, {"pompa_aquarium": "PULSE"}, "Pulsa Pompa Aquarium (Refill Air)")
                st.toast("Pulsa Pompa Aquarium (Refill) dipicu!")
        with c2:
            aq_is_on = ma.get("pompa_aquarium", 0) == 1
            lbl_aq = "⚪ Matikan Pompa Aquarium" if aq_is_on else "🟢 Nyalakan Pompa Aquarium"
            if st.button(lbl_aq, width="stretch", key="man_aq_toggle"):
                nxt = "OFF" if aq_is_on else "ON"
                kirim_perintah_manual(client, mqtt_ok, mode_hardware, {"pompa_aquarium": nxt}, f"Pompa Aquarium -> {nxt}")
                st.rerun()
        with c3:
            if st.button("💧 Pulsa Peristaltik 1 (AB Mix A)", width="stretch", key="man_p1"):
                kirim_perintah_manual(client, mqtt_ok, mode_hardware, {"peristaltik_1": "PULSE"}, "Pulsa Peristaltik 1 (AB Mix A)")
                st.toast("Pulsa Peristaltik 1 (AB Mix A) dipicu!")
        with c4:
            if st.button("💧 Pulsa Peristaltik 2 (AB Mix B)", width="stretch", key="man_p2"):
                kirim_perintah_manual(client, mqtt_ok, mode_hardware, {"peristaltik_2": "PULSE"}, "Pulsa Peristaltik 2 (AB Mix B)")
                st.toast("Pulsa Peristaltik 2 (AB Mix B) dipicu!")

        c5, c6 = st.columns(2)
        with c5:
            if st.button("🧪 Pulsa Peristaltik 1 + 2 (AB Mix A & B)", width="stretch", key="man_p12"):
                kirim_perintah_manual(
                    client, mqtt_ok, mode_hardware,
                    {"peristaltik_1": "PULSE", "peristaltik_2": "PULSE"},
                    "Pulsa Peristaltik 1 & 2 (AB Mix A & B)",
                )
                st.toast("Pulsa Peristaltik 1 & 2 dipicu!")
        with c6:
            if st.button("🛑 Stop Semua Pompa", type="primary", width="stretch", key="man_stop"):
                kirim_perintah_manual(client, mqtt_ok, mode_hardware, {"stop_all": "ON"}, "Emergency Stop Semua Pompa")
                st.warning("Perintah hentikan semua pompa dikirim.")

        p1, p2, p3, p4 = st.columns([1, 1, 1, 1.5], vertical_alignment="center")
        if p1.button("🟢 Pilot Hijau", width="stretch", key="man_ph"):
            kirim_perintah_manual(
                client, mqtt_ok, mode_hardware,
                {"pilot_hijau": "ON", "pilot_kuning": "OFF", "pilot_merah": "OFF"},
                "Pilot Lamp -> Hijau",
            )
            st.rerun()
        if p2.button("🟡 Pilot Kuning", width="stretch", key="man_pk"):
            kirim_perintah_manual(
                client, mqtt_ok, mode_hardware,
                {"pilot_hijau": "OFF", "pilot_kuning": "ON", "pilot_merah": "OFF"},
                "Pilot Lamp -> Kuning",
            )
            st.rerun()
        if p3.button("🔴 Pilot Merah", width="stretch", key="man_pm"):
            kirim_perintah_manual(
                client, mqtt_ok, mode_hardware,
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


def render_live_section(mode_hardware, S, bundle, model_source, metrik, menit, client):
    """Merender tampilan utama bergaya referensi: Hero -> KPI Cards -> Manual Panel (jika MANUAL) -> Donut + Tren -> Tabel."""
    if mode_hardware:
        d, pred = data_mode_hardware(bundle, model_source)
        if st.session_state.control_mode == "MANUAL":
            d.update(st.session_state.manual_actuators)
            pred["dosing_alasan"] = "Mode MANUAL aktif -- kendali operator"
        row = {
            "ts": datetime.now(),
            **d,
            "pred_label": pred["label"],
            "pred_confidence": pred["confidence"],
            "dosing_alasan": pred["dosing_alasan"],
            "sumber": f"Mode Hardware ({st.session_state.control_mode})",
        }
        st.session_state.hw_hist.append(row)
        if pred["dosing_triggered"] and st.session_state.control_mode == "AUTO":
            st.session_state.hw_dosing_count += 1
        st.session_state.hw_last_pred = pred
        dosing_count = st.session_state.hw_dosing_count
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

    render_hero_banner(mode_hardware, mqtt_ok, d, pred, st.session_state.mqtt_dev)

    if st.session_state.control_mode == "MANUAL":
        render_manual_control_panel(client, mqtt_ok, mode_hardware)

    if d:
        render_kpi_grid(d, pred, dosing_count)

        st.write("")
        df = get_history_df(mode_hardware, S)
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
                "Aktifkan **Mode Hardware** di sidebar untuk demo langsung, "
                "atau gunakan tab **Uji Prediksi AI/ML** untuk menguji input manual."
            )


@st.fragment(run_every=2)
def live_fragment_auto(mode_hardware, S, bundle, model_source, metrik, menit, client):
    render_live_section(mode_hardware, S, bundle, model_source, metrik, menit, client)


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
            st.session_state.get("toggle_mode_hardware", False),
            {"mode": mode_pilihan},
            f"Switch ke Mode {mode_pilihan}",
        )
        st.rerun()

    st.divider()
    mode_hardware = st.toggle("Mode Hardware", value=False, key="toggle_mode_hardware")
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

    with st.expander("📏 Kalibrasi Tandon & Batas Air", expanded=False):
        with st.form("form_kalibrasi_tandon"):
            tandon_in = st.number_input(
                "Tinggi Tandon Total (cm)",
                min_value=10.0,
                max_value=300.0,
                value=float(st.session_state.tinggi_tandon_cm),
                step=1.0,
            )
            waspada_in = st.number_input(
                "Batas Waspada Air (cm)",
                min_value=5.0,
                max_value=280.0,
                value=float(st.session_state.batas_waspada_cm),
                step=1.0,
            )
            kurang_in = st.number_input(
                "Batas Air Kurang -> Pompa Aquarium (cm)",
                min_value=5.0,
                max_value=290.0,
                value=float(st.session_state.batas_kurang_cm),
                step=1.0,
            )
            if st.form_submit_button("Simpan Parameter Tandon", width="stretch"):
                st.session_state.tinggi_tandon_cm = float(tandon_in)
                st.session_state.batas_waspada_cm = float(waspada_in)
                st.session_state.batas_kurang_cm = float(kurang_in)
                st.success("Parameter tandon diperbarui.")

    with st.expander("🤖 Model AI/ML (.pkl)", expanded=False):
        uploaded_model = st.file_uploader("Unggah model .pkl (opsional)", type=["pkl"])
        bundle, model_source = find_model_bundle(uploaded_model)
        if bundle is not None:
            st.success(f"Aktif: {model_source}")
        else:
            st.info("Belum ada `hydroponics_model.pkl`. Memakai MQTT / fallback aturan.")

    if st.button("🗑️ Reset Riwayat Sesi", width="stretch"):
        st.session_state.hw_hist.clear()
        st.session_state.hw_dosing_count = 0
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
        live_fragment_auto(mode_hardware, S, bundle, model_source, metrik, menit, client)
    else:
        render_live_section(mode_hardware, S, bundle, model_source, metrik, menit, client)

elif st.session_state.active_menu == "uji_ml":
    with st.container(border=True):
        st.subheader("Mode Hardware Input Sensor & Prediksi Model AI/ML")
        st.caption(
            "Masukkan nilai parameter hidroponik di bawah untuk menguji prediksi model AI/ML, "
            "rekomendasi aktuator, dan status dosing. Semua hasil uji tersimpan di `session_state`."
        )

        with st.form("form_uji_prediksi"):
            c1, c2, c3 = st.columns(3)
            in_suhu_air = c1.number_input("Suhu Air (°C)", min_value=0.0, max_value=60.0, value=25.0, step=0.5)
            in_jarak = c2.number_input("Jarak Air Ultrasonik (cm)", min_value=0.0, max_value=300.0, value=14.0, step=1.0)
            in_catatan = c3.text_input("Catatan skenario (opsional)", value=st.session_state.catatan_sesi)

            simpan_ke_riwayat = st.checkbox("Tambahkan hasil uji ke riwayat tabel mode hardware", value=True)
            submitted = st.form_submit_button("🔍 Jalankan Prediksi AI/ML", type="primary", width="stretch")

    if submitted:
        st.session_state.catatan_sesi = in_catatan
        sensor_input = {
            "suhu_air": float(in_suhu_air),
            "jarak": float(in_jarak),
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
            st.session_state.hw_hist.append(record)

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
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Pilot Lamp", pilot_aktif.split(" ")[1] if " " in pilot_aktif else pilot_aktif)
            r2.metric("Pompa Aquarium (Refill)", "PULSE" if aksi["pompa_aquarium"] else "OFF")
            r3.metric("Peristaltik 1 (AB Mix A)", "PULSE" if aksi["peristaltik_1"] else "OFF")
            r4.metric("Peristaltik 2 (AB Mix B)", "PULSE" if aksi["peristaltik_2"] else "OFF")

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
            ["Sesuai Mode Aktif", "Riwayat Mode Hardware & Uji Form", "Riwayat MQTT Live"],
            horizontal=True,
            key="sumber_data_tabel",
        )
        if sumber_tbl == "Riwayat Mode Hardware & Uji Form":
            df_all = get_history_df(True, S)
        elif sumber_tbl == "Riwayat MQTT Live":
            df_all = get_history_df(False, S)
        else:
            df_all = get_history_df(mode_hardware, S)

        if df_all.empty:
            st.info(
                "Belum ada data riwayat. Aktifkan **Mode Hardware**, kirim telemetry dari ESP32/MQTT, "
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
        df_ctx = get_history_df(mode_hardware, S)
        if not mode_hardware:
            with S.lock:
                d_cur = dict(S.last) if S.last else None
                p_cur = dict(S.pred) if S.pred else None
        else:
            d_cur = dict(st.session_state.hw_hist[-1]) if st.session_state.hw_hist else None
            p_cur = dict(st.session_state.hw_last_pred) if st.session_state.hw_last_pred else None

        tinggi_tandon = st.session_state.get("tinggi_tandon_cm", TINGGI_TANDON_DEFAULT)
        batas_waspada = st.session_state.get("batas_waspada_cm", JARAK_AIR_WASPADA)
        batas_kurang = st.session_state.get("batas_kurang_cm", JARAK_AIR_KURANG)
        baris = [
            f"Sistem: Smart Hydroponics AIoT Kangkung (Sensor: Suhu Air DS18B20 & Ultrasonik HC-SR04; "
            f"Aktuator: 1 Pompa Aquarium refill tandon + 2 Pompa Peristaltik AB Mix A & B). "
            f"Target suhu air ideal {SUHU_AIR_MIN}-{SUHU_AIR_MAX}°C, Tinggi tandon {tinggi_tandon:.0f} cm, "
            f"Waspada >= {batas_waspada:.0f} cm, Air Kurang >= {batas_kurang:.0f} cm."
        ]
        if d_cur:
            suhu_cur = d_cur.get("suhu_air") if d_cur.get("suhu_air") is not None else d_cur.get("suhu")
            baris.append(
                f"Pembacaan sensor aktual: Suhu Air={suhu_cur}°C, "
                f"Jarak Air Ultrasonik={d_cur.get('jarak')} cm, "
                f"Pompa Aquarium={'ON' if d_cur.get('pompa_aquarium') == 1 else 'OFF'}, "
                f"Peristaltik 1={'ON' if d_cur.get('peristaltik_1') == 1 else 'OFF'}, "
                f"Peristaltik 2={'ON' if d_cur.get('peristaltik_2') == 1 else 'OFF'}."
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
            for col in ["suhu_air", "jarak"]:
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
            "Anda adalah AI Assistant agronomi untuk proyek Smart Hydroponics Kangkung (Bit&Byte). "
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
            "Tanyakan kondisi larutan nutrisi kangkung atau hasil prediksi ML dalam bahasa alami. "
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
        if qp1.button("Analisis kondisi tandon", width="stretch"):
            quick_q = "Bagaimana kondisi suhu air dan level air tandon hidroponik kangkung saat ini berdasarkan data sensor dan prediksi ML?"
        if qp2.button("Perlu isi air / nutrisi?", width="stretch"):
            quick_q = "Apakah Pompa Aquarium perlu mengisi air atau Peristaltik 1 & 2 perlu dosing AB Mix sekarang? Jelaskan alasannya."
        if qp3.button("Ringkas tren historis", width="stretch"):
            quick_q = "Ringkas tren historis suhu air dan jarak ultrasonik tandon dari data yang tercatat."
        if qp4.button("🗑️ Bersihkan Chat", width="stretch"):
            st.session_state.ai_messages = []
            st.rerun()

        with st.form("form_ai_assistant", clear_on_submit=True):
            prompt_in = st.text_input(
                "Tulis pertanyaan Anda tentang kondisi hidroponik kangkung...",
                placeholder="Contoh: Kenapa statusnya Air_Kurang dan kapan Pompa Aquarium menyala?",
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
