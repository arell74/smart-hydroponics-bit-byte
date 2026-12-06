"""
data_logger.py
Mencatat telemetry sensor (suhu, kelembapan, jarak air, pH, TDS) dari
broker MQTT (topik `hidroponik/sensor/data`, QoS 0) ke file CSV untuk
dipakai sebagai dataset training ML.

PENTING: jalankan skrip ini SAMBIL mengubah-ubah kondisi fisik tandon
(level air, pH larutan, konsentrasi nutrisi PPM) supaya dataset mencakup
keempat kelas (Optimal, Perlu_Nutrisi, Perlu_Koreksi_pH, Air_Kurang).

Pemakaian:
    pip install paho-mqtt
    python data_logger.py --out dataset_mentah.csv
"""
import argparse
import csv
import json
import os
from datetime import datetime

import paho.mqtt.client as mqtt

FIELDS = ["timestamp", "suhu", "hum", "jarak", "ph", "ppm"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "broker.hivemq.com"))
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    ap.add_argument("--topic", default=os.getenv("MQTT_SENSOR_TOPIC", "hidroponik/sensor/data"))
    ap.add_argument("--out", default="dataset_mentah.csv")
    args = ap.parse_args()

    is_new = not os.path.exists(args.out)
    f = open(args.out, "a", newline="")
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    if is_new:
        writer.writeheader()

    count = {"n": 0}

    def on_connect(c, u, flags, rc, props=None):
        print(f"[MQTT] tersambung, berlangganan {args.topic} (QoS 0)")
        c.subscribe(args.topic, qos=0)

    def on_message(c, u, msg):
        try:
            d = json.loads(msg.payload.decode())
        except Exception:
            return
        if d.get("jarak") is None or d.get("ph") is None or d.get("ppm") is None:
            return  # lewati baris dengan sensor utama error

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
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print(f"\nSelesai. Total {count['n']} baris disimpan ke {args.out}")
    finally:
        f.close()


if __name__ == "__main__":
    main()
