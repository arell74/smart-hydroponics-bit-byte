"""
auto_label.py
Menambahkan kolom label 4 kelas operasional tandon budidaya Kangkung (Ipomoea aquatica)
ke dataset mentah hasil data_logger.py:
  1. Optimal            (jarak air < 20 cm, suhu air 20.0 - 30.0 °C)
  2. Waspada_Air        (20 cm <= jarak air < 25 cm, suhu air normal)
  3. Suhu_Air_Abnormal  (suhu air < 20.0 °C atau > 30.0 °C, air cukup)
  4. Air_Kurang         (jarak air >= 25 cm -> tandon perlu diisi Pompa Aquarium)

Catatan: Sesuaikan konstanta JARAK_AIR_WASPADA dan JARAK_AIR_KURANG dengan
tinggi fisik tandon Anda.

Label di sini dipakai sebagai TARGET untuk melatih model ML, bukan sebagai
logika kontrol runtime. Saat runtime, seluruh keputusan aktuator & pilot lamp
mengikuti output model.predict() di predict_service.py.

Pemakaian:
    pip install pandas
    python auto_label.py --in dataset_mentah.csv --out dataset_berlabel.csv
"""
import argparse

import pandas as pd

JARAK_AIR_WASPADA = 20.0
JARAK_AIR_KURANG = 25.0
SUHU_AIR_MIN = 20.0
SUHU_AIR_MAX = 30.0

KELAS_TARGET = ["Optimal", "Waspada_Air", "Suhu_Air_Abnormal", "Air_Kurang"]


def label_baris(row):
    """Menentukan label prioritas keselamatan operasional tandon (4 kelas)."""
    jarak = row.get("jarak")
    suhu_air = row.get("suhu_air")

    if pd.isna(jarak) or pd.isna(suhu_air):
        return None

    # Prioritas 1: Pastikan air tandon cukup (jika kurang, isi dengan Pompa Aquarium)
    if float(jarak) >= JARAK_AIR_KURANG:
        return "Air_Kurang"
    # Prioritas 2: Suhu air di luar rentang ideal kangkung (20.0 - 30.0 °C)
    if float(suhu_air) < SUHU_AIR_MIN or float(suhu_air) > SUHU_AIR_MAX:
        return "Suhu_Air_Abnormal"
    # Prioritas 3: Level air mulai menyusut (siaga refill)
    if float(jarak) >= JARAK_AIR_WASPADA:
        return "Waspada_Air"
    return "Optimal"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="dataset_mentah.csv")
    ap.add_argument("--out", default="dataset_berlabel.csv")
    args = ap.parse_args()

    df = pd.read_csv(args.inp)
    if "suhu_air" not in df.columns and "suhu" in df.columns:
        df["suhu_air"] = df["suhu"]
    df["label"] = df.apply(label_baris, axis=1)
    df = df.dropna(subset=["label"])
    df.to_csv(args.out, index=False)

    print(f"Total baris berlabel: {len(df)}")
    print("Distribusi kelas:")
    print(df["label"].value_counts())

    for kelas in KELAS_TARGET:
        n = int((df["label"] == kelas).sum())
        if n < 25:
            print(
                f"PERINGATAN: kelas '{kelas}' cuma {n} baris -- kumpulkan data "
                f"tambahan dari kondisi sensor riil yang memicu kelas tersebut."
            )

    if len(df) < 150:
        print(
            f"PERINGATAN: total {len(df)} baris, masih di bawah syarat "
            f"minimal 150 baris dari panduan SIC Batch 8."
        )


if __name__ == "__main__":
    main()
