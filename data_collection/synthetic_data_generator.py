"""
synthetic_data_generator.py

ALAT BANTU TESTING PIPELINE -- BUKAN dataset final untuk dikumpulkan ke dosen.

Panduan SIC Batch 8 mewajibkan dataset riil dari pembacaan sensor tandon.
Skrip ini HANYA untuk menguji pipeline train_model.py dan dashboard berjalan
dengan skema 4 kelas (suhu_air + jarak ultrasonik) sebelum pengambilan data
sensor riil selesai.

Pemakaian:
    pip install pandas
    python synthetic_data_generator.py --n 200 --out dataset_uji_coba.csv
"""
import argparse
import random

import pandas as pd

KELAS = ["Optimal", "Waspada_Air", "Suhu_Air_Abnormal", "Air_Kurang"]


def buat_baris(kelas):
    if kelas == "Optimal":
        return dict(
            suhu_air=round(random.uniform(21.0, 29.0), 1),
            jarak=round(random.uniform(7.0, 19.0), 0),
        )
    if kelas == "Waspada_Air":
        return dict(
            suhu_air=round(random.uniform(21.0, 29.0), 1),
            jarak=round(random.uniform(20.0, 24.0), 0),
        )
    if kelas == "Suhu_Air_Abnormal":
        suhu_val = random.choice([random.uniform(15.0, 19.5), random.uniform(30.5, 36.0)])
        return dict(
            suhu_air=round(suhu_val, 1),
            jarak=round(random.uniform(8.0, 23.0), 0),
        )
    # Air_Kurang
    return dict(
        suhu_air=round(random.uniform(20.0, 31.0), 1),
        jarak=round(random.uniform(25.0, 38.0), 0),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="dataset_uji_coba.csv")
    args = ap.parse_args()

    rows = []
    for i in range(args.n):
        kelas = KELAS[i % len(KELAS)]
        r = buat_baris(kelas)
        r["label"] = kelas
        rows.append(r)

    random.shuffle(rows)
    pd.DataFrame(rows).to_csv(args.out, index=False)
    print(f"{args.n} baris data UJI COBA (4 kelas) disimpan ke {args.out}")
    print("PERINGATAN: hanya untuk tes pipeline, bukan dataset final.")


if __name__ == "__main__":
    main()
