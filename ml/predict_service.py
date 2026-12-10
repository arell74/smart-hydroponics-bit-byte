"""
predict_service.py
Jembatan IoT + AI: berlangganan telemetry sensor dari ESP32 lewat MQTT
(`hidroponik/sensor/data`, QoS 0), memuat `hydroponics_model.pkl` satu kali
saat inisialisasi, memprediksi 4 kelas operasional (Optimal, Perlu_Nutrisi,
Perlu_Koreksi_pH, Air_Kurang), lalu mengirim balik perintah aktuator &
pilot lamp ke topik `hidroponik/control/cmd` dengan QoS 1.

Konfigurasi mendukung environment variables (.env) maupun argumen CLI:
  MQTT_HOST, MQTT_PORT, MQTT_SENSOR_TOPIC, MQTT_CONTROL_TOPIC, MODEL_PATH

Pemakaian:
    pip install -r ../requirements.txt
    python predict_service.py --model hydroponics_model.pkl
"""
import argparse
import json
import os
import time

import joblib
import pandas as pd
import paho.mqtt.client as mqtt

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEFAULT_FITUR = ["suhu", "hum", "jarak", "ph", "ppm"]
DOSE_COOLDOWN_SEC = int(os.getenv("DOSE_COOLDOWN_SEC", "300"))
REFILL_COOLDOWN_SEC = int(os.getenv("REFILL_COOLDOWN_SEC", "120"))
MAX_DOSES_PER_HOUR = int(os.getenv("MAX_DOSES_PER_HOUR", "6"))
PH_TARGET_TENGAH = 5.85


class ActionGuard:
    """Pengaman cooldown dan batas pulsa per jam per jenis pompa."""

    def __init__(self, cooldown_sec, max_per_hour):
        self.cooldown_sec = cooldown_sec
        self.max_per_hour = max_per_hour
        self.last_ts = 0.0
        self.riwayat = []

    def boleh_picu(self, now):
        sisa = self.cooldown_sec - (now - self.last_ts)
        if sisa > 0:
            return False, f"cooldown {sisa:.0f} detik lagi"
        self.riwayat = [t for t in self.riwayat if now - t < 3600]
        if len(self.riwayat) >= self.max_per_hour:
            return False, "batas maksimum pulsa per jam tercapai"
        return True, "ok"

    def catat(self, now):
        self.last_ts = now
        self.riwayat.append(now)


def ekstrak_model_dan_fitur(loaded):
    """Mendukung model scikit-learn langsung (hydroponics_model.pkl) maupun dict bundel."""
    if isinstance(loaded, dict) and "model" in loaded:
        model = loaded["model"]
        fitur = list(loaded.get("fitur", DEFAULT_FITUR))
    else:
        model = loaded
        fitur = list(getattr(model, "feature_names_in_", DEFAULT_FITUR))
    return model, fitur


def tentukan_perintah_ml(label, data, guards, now):
    """Memetakan label hasil prediksi model ML menjadi payload perintah aktuator & pilot lamp."""
    cmd = {
        "sirkulasi": "ON",
        "ab_a": "OFF",
        "ab_b": "OFF",
        "ph_down": "OFF",
        "ph_up": "OFF",
        "refill": "OFF",
        "pilot_hijau": "OFF",
        "pilot_kuning": "OFF",
        "pilot_merah": "OFF",
    }
    dosing_triggered = False
    alasan = "kondisi optimal -- tidak ada dosing"

    if label == "Optimal":
        cmd["pilot_hijau"] = "ON"

    elif label == "Perlu_Nutrisi":
        cmd["pilot_kuning"] = "ON"
        boleh, alasan = guards["nutrisi"].boleh_picu(now)
        if boleh:
            cmd["ab_a"] = "PULSE"
            cmd["ab_b"] = "PULSE"
            guards["nutrisi"].catat(now)
            dosing_triggered = True
            alasan = "pulsa AB Mix A & B dipicu"

    elif label == "Perlu_Koreksi_pH":
        cmd["pilot_kuning"] = "ON"
        boleh, alasan = guards["ph"].boleh_picu(now)
        if boleh:
            ph_val = data.get("ph")
            if ph_val is not None and float(ph_val) < PH_TARGET_TENGAH:
                cmd["ph_up"] = "PULSE"
                alasan = "pulsa pH+ dipicu"
            else:
                cmd["ph_down"] = "PULSE"
                alasan = "pulsa pH- dipicu"
            guards["ph"].catat(now)
            dosing_triggered = True

    elif label == "Air_Kurang":
        cmd["pilot_merah"] = "ON"
        cmd["sirkulasi"] = "OFF"
        boleh, alasan = guards["refill"].boleh_picu(now)
        if boleh:
            cmd["refill"] = "PULSE"
            guards["refill"].catat(now)
            dosing_triggered = True
            alasan = "pulsa refill air baku dipicu"
    else:
        cmd["pilot_kuning"] = "ON"
        alasan = f"label tidak dikenal ({label})"

    return cmd, dosing_triggered, alasan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "broker.hivemq.com"))
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    ap.add_argument("--sensor_topic", default=os.getenv("MQTT_SENSOR_TOPIC", "hidroponik/sensor/data"))
    ap.add_argument("--control_topic", default=os.getenv("MQTT_CONTROL_TOPIC", "hidroponik/control/cmd"))
    ap.add_argument("--model", default=os.getenv("MODEL_PATH", "hydroponics_model.pkl"))
    args = ap.parse_args()

    # Memuat model satu kali saat inisialisasi sebelum masuk ke loop MQTT
    loaded = joblib.load(args.model)
    model, fitur = ekstrak_model_dan_fitur(loaded)
    print(f"[predict_service] model dimuat dari {args.model} | fitur={fitur}")

    guards = {
        "nutrisi": ActionGuard(DOSE_COOLDOWN_SEC, MAX_DOSES_PER_HOUR),
        "ph": ActionGuard(DOSE_COOLDOWN_SEC, MAX_DOSES_PER_HOUR),
        "refill": ActionGuard(REFILL_COOLDOWN_SEC, MAX_DOSES_PER_HOUR),
    }
    state = {"mode": "AUTO"}

    def on_connect(c, u, flags, rc, props=None):
        print(
            f"[predict_service] tersambung ke {args.host}:{args.port} | "
            f"subscribe {args.sensor_topic} (QoS 0) & {args.control_topic} (QoS 1)"
        )
        c.subscribe(args.sensor_topic, qos=0)
        c.subscribe(args.control_topic, qos=1)

    def on_message(c, u, msg):
        try:
            d = json.loads(msg.payload.decode())
        except Exception:
            return

        # Tangani perpindahan mode AUTO/MANUAL dari operator (abaikan echo origin="ml")
        if msg.topic == args.control_topic:
            if d.get("origin") == "manual" and d.get("mode") in ("AUTO", "MANUAL"):
                state["mode"] = d["mode"]
                print(f"[predict_service] Mode sistem diubah ke: {state['mode']}")
            return

        baris = {f: d.get(f) for f in fitur}
        if any(v is None for v in baris.values()):
            print("[predict_service] lewati: ada fitur sensor null di payload")
            return

        X = pd.DataFrame([baris])
        label = str(model.predict(X)[0])
        probs = {}
        if hasattr(model, "predict_proba"):
            proba_arr = model.predict_proba(X)[0]
            classes = [str(k) for k in getattr(model, "classes_", [])]
            probs = {k: round(float(v), 3) for k, v in zip(classes, proba_arr)}
            proba = float(max(proba_arr))
        else:
            proba = 1.0

        if state["mode"] == "MANUAL":
            payload = {
                "mode": "MANUAL",
                "origin": "ml",
                "label": label,
                "confidence": round(proba, 3),
                "probs": probs,
                "dosing_triggered": False,
                "dosing_alasan": "Mode MANUAL aktif -- aktuator dikendalikan operator",
            }
            c.publish(args.control_topic, json.dumps(payload), qos=1)
            print(f"[predict][MANUAL] {baris} -> {label} ({proba:.2f}) | aktuator di-skip")
            return

        now = time.time()
        cmd, dosing_triggered, alasan = tentukan_perintah_ml(label, d, guards, now)

        payload = {
            "mode": "AUTO",
            "origin": "ml",
            "label": label,
            "confidence": round(proba, 3),
            "probs": probs,
            "dosing_triggered": dosing_triggered,
            "dosing_alasan": alasan,
            **cmd,
        }
        # QoS 1: perintah aktuator & pilot lamp terjamin terkirim minimal satu kali
        c.publish(args.control_topic, json.dumps(payload), qos=1)
        print(f"[predict][AUTO] {baris} -> {label} ({proba:.2f}) | cmd={cmd} ({alasan})")

    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:
        client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port, 60)
    client.loop_forever()


if __name__ == "__main__":
    main()
