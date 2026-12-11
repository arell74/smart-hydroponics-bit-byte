"""
predict_service.py
Jembatan IoT + AI: berlangganan telemetry sensor dari ESP32 lewat MQTT
(`hidroponik/sensor/data`, QoS 0), memuat `hydroponics_model.pkl` satu kali
saat inisialisasi, memprediksi 4 kelas operasional tandon (Optimal, Waspada_Air,
Suhu_Air_Abnormal, Air_Kurang), lalu mengirim balik perintah aktuator
(1 Pompa Aquarium untuk refill air tandon, 2 Pompa Peristaltik untuk AB Mix A & B)
& pilot lamp ke topik `hidroponik/control/cmd` dengan QoS 1.

Konfigurasi mendukung environment variables (.env) maupun argumen CLI:
  MQTT_HOST, MQTT_PORT, MQTT_SENSOR_TOPIC, MQTT_CONTROL_TOPIC, MODEL_PATH,
  REFILL_COOLDOWN_SEC, DOSE_COOLDOWN_SEC, MAX_DOSES_PER_HOUR,
  AUTO_DOSING_SETELAH_REFILL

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

DEFAULT_FITUR = ["suhu_air", "jarak"]
DOSE_COOLDOWN_SEC = int(os.getenv("DOSE_COOLDOWN_SEC", "300"))
REFILL_COOLDOWN_SEC = int(os.getenv("REFILL_COOLDOWN_SEC", "60"))
MAX_DOSES_PER_HOUR = int(os.getenv("MAX_DOSES_PER_HOUR", "12"))
AUTO_DOSING_SETELAH_REFILL = os.getenv("AUTO_DOSING_SETELAH_REFILL", "true").lower() in ("1", "true", "yes")


class ActionGuard:
    """Pengaman cooldown dan batas pulsa per jam per jenis pompa."""

    def __init__(self, cooldown_sec, max_per_hour):
        self.cooldown_sec = cooldown_sec
        self.max_per_hour = max_per_hour
        self.last_ts = None
        self.riwayat = []

    def boleh_picu(self, now):
        if self.last_ts is not None:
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


def tentukan_perintah_ml(label, guards, now, state):
    """Memetakan label hasil prediksi model ML menjadi perintah 3 pompa & pilot lamp."""
    cmd = {
        "pompa_aquarium": "OFF",
        "peristaltik_1": "OFF",
        "peristaltik_2": "OFF",
        "pilot_hijau": "OFF",
        "pilot_kuning": "OFF",
        "pilot_merah": "OFF",
    }
    dosing_triggered = False
    alasan = "kondisi tandon optimal -- semua pompa standby"

    if label == "Optimal":
        cmd["pilot_hijau"] = "ON"
        # Jika baru selesai refill air tandon dan opsi aktif, picu 1 pulsa nutrisi AB Mix A & B
        if state.get("perlu_dosing_pasca_refill") and AUTO_DOSING_SETELAH_REFILL:
            boleh_nut, alasan_nut = guards["nutrisi"].boleh_picu(now)
            if boleh_nut:
                cmd["peristaltik_1"] = "PULSE"
                cmd["peristaltik_2"] = "PULSE"
                guards["nutrisi"].catat(now)
                state["perlu_dosing_pasca_refill"] = False
                dosing_triggered = True
                alasan = "air kembali optimal -- pulsa Peristaltik 1 & 2 (AB Mix A/B) pasca-refill"
            else:
                alasan = f"optimal pasca-refill (nutrisi menunggu {alasan_nut})"

    elif label == "Waspada_Air":
        cmd["pilot_kuning"] = "ON"
        alasan = "air tandon mulai menyusut -- siaga pengisian"

    elif label == "Suhu_Air_Abnormal":
        cmd["pilot_kuning"] = "ON"
        alasan = "suhu air di luar rentang ideal kangkung (20-30°C) -- dosing nutrisi ditahan"

    elif label == "Air_Kurang":
        cmd["pilot_merah"] = "ON"
        boleh, alasan_refill = guards["refill"].boleh_picu(now)
        if boleh:
            cmd["pompa_aquarium"] = "PULSE"
            guards["refill"].catat(now)
            state["perlu_dosing_pasca_refill"] = True
            dosing_triggered = True
            alasan = "air tandon kurang -- pulsa Pompa Aquarium (refill air) dipicu"
        else:
            alasan = f"air kurang (pompa aquarium {alasan_refill})"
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
        "refill": ActionGuard(REFILL_COOLDOWN_SEC, MAX_DOSES_PER_HOUR),
    }
    state = {"mode": "AUTO", "perlu_dosing_pasca_refill": False}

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

        # Dukung payload `suhu_air` maupun fallback `suhu`
        if "suhu_air" not in d and "suhu" in d:
            d["suhu_air"] = d["suhu"]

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
                "dosing_alasan": "Mode MANUAL aktif -- pompa dikendalikan operator",
            }
            c.publish(args.control_topic, json.dumps(payload), qos=1)
            print(f"[predict][MANUAL] {baris} -> {label} ({proba:.2f}) | aktuator di-skip")
            return

        now = time.time()
        cmd, dosing_triggered, alasan = tentukan_perintah_ml(label, guards, now, state)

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
