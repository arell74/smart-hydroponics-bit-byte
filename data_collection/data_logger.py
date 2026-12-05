"""
data_logger.py
Mencatat telemetry sensor (suhu, kelembapan, jarak air, pH, TDS) dari
broker MQTT ke file CSV, untuk dipakai sebagai dataset training ML.

PENTING: jalankan skrip ini SAMBIL mengubah-ubah kondisi fisik tandon
(suhu, ketinggian air, larutan nutrisi) -- bukan cuma dibiarkan diam
di meja -- supaya dataset benar-benar mencakup ketiga kelas (Normal,
Waspada, Kritis). Kalau dibiarkan diam, hampir semua baris akan
berlabel "Normal" dan model tidak akan belajar apa-apa.

Pemakaian:
    pip install paho-mqtt
    python data_logger.py --out dataset_mentah.csv --device bitbyte_ml_uniku
"""
import argparse
import csv
import os
import json
from datetime import datetime

import paho.mqtt.client as mqtt

FIELDS = ["timestamp", "suhu", "hum", "jarak", "ph", "ppm"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--device", default="bitbyte_ml_uniku")
    ap.add_argument("--out", default="dataset_mentah.csv")
    args = ap.parse_args()

    base = f"hidroponik/{args.device}/"
    topic_telemetry = base + "telemetry"

    is_new = not os.path.exists(args.out)
    f = open(args.out, "a", newline="")
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    if is_new:
        writer.writeheader()

    count = {"n": 0}

    def on_connect(c, u, flags, rc, props=None):
        print(f"[MQTT] tersambung, berlangganan {topic_telemetry}")
        c.subscribe(topic_telemetry)

    def on_message(c, u, msg):
        try:
            d = json.loads(msg.payload.decode())
        except Exception:
            return
        if d.get("suhu") is None or d.get("jarak") is None:
            return  # lewati baris dengan sensor error, supaya dataset bersih

        row = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "suhu": d.get("suhu"),
            "hum": d.get("hum"),
            "jarak": d.get("jarak"),
            "ph": d.get("ph"),
            "ppm": d.get("ppm"),
        }
        writer.writerow(row)
        f.flush()
        count["n"] += 1
        if count["n"] % 10 == 0:
            print(f"[LOG] {count['n']} baris tersimpan ke {args.out}")

    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:
        client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port, 60)

    print("Mulai mencatat... tekan Ctrl+C untuk berhenti.")
    print("Ingat: ubah-ubah kondisi fisik supaya dataset mencakup 3 kelas.")
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print(f"\nSelesai. Total {count['n']} baris disimpan ke {args.out}")
    finally:
        f.close()


if __name__ == "__main__":
    main()
