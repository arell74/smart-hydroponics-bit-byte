"""
predict_service.py
Jembatan IoT + AI: berlangganan telemetry sensor dari ESP32 lewat MQTT,
menjalankan model ML untuk memprediksi kondisi (Normal/Waspada/Kritis),
lalu mengirim balik perintah aktuator (kipas/pompa/buzzer) sesuai hasil
PREDIKSI MODEL -- bukan berdasarkan ambang batas manual lagi.

Selain itu, skrip ini juga mengelola DOSING NUTRISI OTOMATIS (pompa
peristaltik) berdasarkan sketsa rancangan dari dosen pembimbing. Dosing
TIDAK memakai label 3 kelas dari model (Normal/Waspada/Kritis adalah
status GABUNGAN dari 5 parameter sekaligus, jadi tidak cukup presisi
untuk tahu PARAMETER MANA yang perlu dikoreksi). Dosing memakai
pengecekan langsung pada nilai PPM saja, dengan beberapa lapis
pengaman supaya tidak overdosis:
  1. Hanya dosing kalau PPM di bawah rentang Normal (< 560).
  2. Tidak dosing kalau sensor air menunjukkan tandon kritis rendah
     (larutan terlalu sedikit -- dosing malah membuatnya terlalu pekat).
  3. Cooldown minimum antar dosing (DOSE_COOLDOWN_SEC) supaya larutan
     sempat tercampur rata sebelum dibaca ulang.
  4. Batas maksimum dosing per jam (MAX_DOSES_PER_HOUR) sebagai
     pengaman kalau sensor TDS rusak/salah baca terus-menerus.
  5. Firmware sendiri membatasi setiap pulsa maksimum beberapa detik
     (lihat esp32_hydroponics_ml.ino) -- pengaman ganda.

Jalankan skrip ini terus-menerus selama demo/pengujian berlangsung,
di terminal terpisah dari dashboard.

Pemakaian:
    pip install paho-mqtt scikit-learn joblib pandas
    python predict_service.py --model model_hidroponik.pkl
"""
import argparse
import json
import time

import joblib
import pandas as pd
import paho.mqtt.client as mqtt

# ---------------- Konfigurasi dosing nutrisi ----------------
PPM_BATAS_DOSING = 560        # dosing dipicu kalau ppm di bawah ini
JARAK_AIR_KRITIS = 200        # cm; jangan dosing kalau air sudah sangat rendah
DOSE_COOLDOWN_SEC = 300       # jeda minimum antar dosing (5 menit)
MAX_DOSES_PER_HOUR = 6        # batas pengaman tambahan


def tentukan_perintah(label, data):
    """Aturan pemicu aktuator berdasarkan LABEL hasil prediksi model,
    bukan ambang batas sensor mentah lagi. Boleh disesuaikan sesuai
    kebutuhan tim, tapi harus tetap mengacu pada `label`, bukan sensor
    mentah secara langsung -- supaya syarat 'output dari hasil prediksi,
    bukan if-else manual' tetap terpenuhi."""
    if label == "Kritis":
        kipas = "ON"
        pompa = "ON" if (data.get("jarak") or 0) >= 180 else "OFF"
        buzzer = "ON"
    elif label == "Waspada":
        kipas = "ON" if (data.get("suhu") or 0) > 32 else "OFF"
        pompa = "ON" if (data.get("jarak") or 0) > 180 else "OFF"
        buzzer = "OFF"
    else:  # Normal
        kipas, pompa, buzzer = "OFF", "OFF", "OFF"
    return kipas, pompa, buzzer


class DosingManager:
    """Mengelola kapan dosing nutrisi BOLEH dipicu. Dipisah dari
    tentukan_perintah() karena dosing adalah aksi koreksi presisi
    (butuh nilai PPM asli + jeda waktu), bukan keputusan klasifikasi."""

    def __init__(self):
        self.last_dose_ts = 0.0
        self.riwayat = []  # timestamp dosing dalam 1 jam terakhir

    def evaluasi(self, now, ppm, jarak):
        if ppm is None:
            return False, "ppm tidak terbaca"
        if ppm >= PPM_BATAS_DOSING:
            return False, "ppm sudah cukup"
        if jarak is not None and jarak >= JARAK_AIR_KRITIS:
            return False, "air tandon kritis rendah -- dosing ditunda"
        sisa_cooldown = DOSE_COOLDOWN_SEC - (now - self.last_dose_ts)
        if sisa_cooldown > 0:
            return False, f"cooldown {sisa_cooldown:.0f} detik lagi"
        self.riwayat = [t for t in self.riwayat if now - t < 3600]
        if len(self.riwayat) >= MAX_DOSES_PER_HOUR:
            return False, "batas maksimum dosing per jam tercapai"
        return True, "ok"

    def catat_dosing(self, now):
        self.last_dose_ts = now
        self.riwayat.append(now)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--device", default="bitbyte_ml_uniku")
    ap.add_argument("--model", default="model_hidroponik.pkl")
    args = ap.parse_args()

    bundel = joblib.load(args.model)
    model, fitur = bundel["model"], bundel["fitur"]
    dosing = DosingManager()

    base = f"hidroponik/{args.device}/"
    topic_telemetry = base + "telemetry"
    topic_pred = base + "prediksi"

    def on_connect(c, u, flags, rc, props=None):
        print(f"[predict_service] tersambung, mendengarkan {topic_telemetry}")
        c.subscribe(topic_telemetry)

    def on_message(c, u, msg):
        try:
            d = json.loads(msg.payload.decode())
        except Exception:
            return
        baris = {f: d.get(f) for f in fitur}
        if any(v is None for v in baris.values()):
            print("[predict_service] lewati: ada sensor error/null di payload")
            return  # jangan mengarang hasil prediksi dari data tidak lengkap

        X = pd.DataFrame([baris])
        label = model.predict(X)[0]
        proba = float(max(model.predict_proba(X)[0]))

        kipas, pompa, buzzer = tentukan_perintah(label, d)

        c.publish(base + "cmd/kipas", kipas)
        c.publish(base + "cmd/pompa", pompa)
        c.publish(base + "cmd/buzzer", buzzer)

        now = time.time()
        boleh_dosing, alasan = dosing.evaluasi(now, d.get("ppm"), d.get("jarak"))
        if boleh_dosing:
            c.publish(base + "cmd/dosing", "PULSE")
            dosing.catat_dosing(now)
            print(f"[dosing] PULSE dipicu (ppm={d.get('ppm')})")
        elif d.get("ppm") is not None and d["ppm"] < PPM_BATAS_DOSING:
            # ppm memang rendah tapi dosing ditahan oleh salah satu pengaman
            print(f"[dosing] ditahan: {alasan} (ppm={d.get('ppm')})")

        c.publish(topic_pred, json.dumps({
            "label": label,
            "confidence": round(proba, 3),
            "dosing_triggered": boleh_dosing,
            "dosing_alasan": alasan,
        }))
        print(
            f"[predict] {baris} -> {label} ({proba:.2f}) | "
            f"kipas={kipas} pompa={pompa} buzzer={buzzer} dosing={boleh_dosing}"
        )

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
