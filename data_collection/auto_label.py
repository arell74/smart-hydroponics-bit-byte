"""
auto_label.py
Menambahkan kolom label (Normal/Waspada/Kritis) ke dataset mentah hasil
data_logger.py, berdasarkan aturan ambang batas yang sama dipakai di
laporan Smart Hydroponics versi rule-based sebelumnya (Bagian 8.3).

Label di sini dipakai sebagai TARGET untuk melatih model ML, bukan
sebagai logika kontrol runtime -- begitu model sudah dilatih, keputusan
aktuator mengikuti hasil model.predict() (lewat predict_service.py),
bukan ambang batas ini lagi. Ini pendekatan umum untuk bootstrap label
saat label manual satu-per-satu tidak praktis untuk ratusan baris.

Pemakaian:
    pip install pandas
    python auto_label.py --in dataset_mentah.csv --out dataset_berlabel.csv
"""
import argparse

import pandas as pd


def status_suhu(v):
    if pd.isna(v):
        return None
    if v > 36:
        return "Kritis"
    if v > 32:
        return "Waspada"
    return "Normal"


def status_hum(v):
    if pd.isna(v):
        return None
    if v > 78:
        return "Kritis"
    if v > 65:
        return "Waspada"
    return "Normal"


def status_air(v):
    if pd.isna(v):
        return None
    if v >= 200:
        return "Kritis"
    if v > 180:
        return "Waspada"
    return "Normal"


def status_ph(v):
    if pd.isna(v):
        return None
    if v < 5.3 or v > 6.7:
        return "Kritis"
    if v < 5.5 or v > 6.5:
        return "Waspada"
    return "Normal"


def status_ppm(v):
    if pd.isna(v):
        return None
    if v < 450 or v > 950:
        return "Kritis"
    if v < 560 or v > 840:
        return "Waspada"
    return "Normal"


URUTAN = {"Normal": 0, "Waspada": 1, "Kritis": 2}


def label_baris(row):
    statuses = [
        status_suhu(row.get("suhu")),
        status_hum(row.get("hum")),
        status_air(row.get("jarak")),
        status_ph(row.get("ph")),
        status_ppm(row.get("ppm")),
    ]
    statuses = [s for s in statuses if s is not None]
    if not statuses:
        return None
    # label = kondisi TERBURUK di antara semua parameter
    return max(statuses, key=lambda s: URUTAN[s])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="dataset_mentah.csv")
    ap.add_argument("--out", default="dataset_berlabel.csv")
    args = ap.parse_args()

    df = pd.read_csv(args.inp)
    df["label"] = df.apply(label_baris, axis=1)
    df = df.dropna(subset=["label"])
    df.to_csv(args.out, index=False)

    print(f"Total baris berlabel: {len(df)}")
    print("Distribusi kelas:")
    print(df["label"].value_counts())

    for kelas in ["Normal", "Waspada", "Kritis"]:
        n = int((df["label"] == kelas).sum())
        if n < 30:
            print(
                f"PERINGATAN: kelas '{kelas}' cuma {n} baris -- kumpulkan data "
                f"tambahan dengan sengaja memicu kondisi ini (mis. angkat "
                f"sensor air, panaskan DHT11, ubah konsentrasi larutan)."
            )

    if len(df) < 150:
        print(
            f"PERINGATAN: total {len(df)} baris, masih di bawah syarat "
            f"minimal 150 baris dari panduan study case."
        )


if __name__ == "__main__":
    main()
