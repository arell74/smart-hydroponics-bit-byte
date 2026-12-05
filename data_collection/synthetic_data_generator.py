"""
synthetic_data_generator.py

ALAT BANTU TESTING -- BUKAN dataset final untuk dikumpulkan ke dosen.

Panduan study case mewajibkan dataset asli dari sensor (bukan dummy).
Skrip ini HANYA untuk menguji apakah pipeline train_model.py dan
dashboard berjalan benar, SEBELUM wiring hardware betul-betul selesai.
Jangan pernah dipakai sebagai dataset_berlabel.csv yang diserahkan.

Pemakaian:
    pip install pandas
    python synthetic_data_generator.py --n 200 --out dataset_uji_coba.csv
"""
import argparse
import random

import pandas as pd


def buat_baris(kelas):
    if kelas == "Normal":
        return dict(
            suhu=random.uniform(24, 30), hum=random.uniform(45, 60),
            jarak=random.uniform(120, 170), ph=random.uniform(5.6, 6.4),
            ppm=random.uniform(600, 800),
        )
    if kelas == "Waspada":
        return dict(
            suhu=random.uniform(33, 35), hum=random.uniform(66, 76),
            jarak=random.uniform(182, 198), ph=random.uniform(5.3, 5.5),
            ppm=random.uniform(560, 599),
        )
    return dict(
        suhu=random.uniform(37, 40), hum=random.uniform(80, 90),
        jarak=random.uniform(205, 250), ph=random.uniform(4.5, 5.0),
        ppm=random.uniform(300, 440),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="dataset_uji_coba.csv")
    args = ap.parse_args()

    rows = []
    for _ in range(args.n):
        kelas = random.choice(["Normal", "Waspada", "Kritis"])
        r = buat_baris(kelas)
        r["label"] = kelas
        rows.append(r)

    pd.DataFrame(rows).to_csv(args.out, index=False)
    print(f"{args.n} baris data SIMULASI disimpan ke {args.out}")
    print("PERINGATAN: ini cuma untuk uji pipeline, bukan dataset final.")


if __name__ == "__main__":
    main()
