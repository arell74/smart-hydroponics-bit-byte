"""
auto_label.py
Menambahkan kolom label 4 kelas operasional budidaya Selada (Lettuce) ke
dataset mentah hasil data_logger.py:
  1. Optimal          (pH 5.5-6.2, PPM 560-840, jarak air < 190 cm)
  2. Perlu_Nutrisi    (PPM < 560)
  3. Perlu_Koreksi_pH (pH < 5.5 atau pH > 6.2)
  4. Air_Kurang       (jarak air >= 190 cm)

Label di sini dipakai sebagai TARGET untuk melatih model ML, bukan sebagai
logika kontrol runtime. Saat runtime, seluruh keputusan aktuator & pilot lamp
mengikuti output model.predict() di predict_service.py.

Pemakaian:
    pip install pandas
    python auto_label.py --in dataset_mentah.csv --out dataset_berlabel.csv
"""
import argparse

import pandas as pd

JARAK_AIR_KURANG = 190.0
PH_MIN_IDEAL = 5.5
PH_MAX_IDEAL = 6.2
PPM_MIN_IDEAL = 560.0

KELAS_TARGET = ["Optimal", "Perlu_Nutrisi", "Perlu_Koreksi_pH", "Air_Kurang"]


def label_baris(row):
    """Menentukan label prioritas keselamatan operasional (4 kelas)."""
    jarak = row.get("jarak")
    ph = row.get("ph")
    ppm = row.get("ppm")

    if pd.isna(jarak) or pd.isna(ph) or pd.isna(ppm):
        return None

    # Prioritas 1: Pastikan air tandon cukup sebelum koreksi larutan lain
    if float(jarak) >= JARAK_AIR_KURANG:
        return "Air_Kurang"
    # Prioritas 2: Koreksi pH di luar rentang ideal selada (5.5 - 6.2)
    if float(ph) < PH_MIN_IDEAL or float(ph) > PH_MAX_IDEAL:
        return "Perlu_Koreksi_pH"
    # Prioritas 3: Penambahan nutrisi AB Mix jika PPM < 560
    if float(ppm) < PPM_MIN_IDEAL:
        return "Perlu_Nutrisi"
    return "Optimal"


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
