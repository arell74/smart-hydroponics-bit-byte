"""
synthetic_data_generator.py

ALAT BANTU TESTING PIPELINE -- BUKAN dataset final untuk dikumpulkan ke dosen.

Panduan SIC Batch 8 mewajibkan dataset riil dari pembacaan sensor tandon.
Skrip ini HANYA untuk menguji pipeline train_model.py dan dashboard berjalan
dengan skema 4 kelas sebelum pengambilan data sensor riil selesai.

Pemakaian:
    pip install pandas
    python synthetic_data_generator.py --n 200 --out dataset_uji_coba.csv
"""
import argparse
import random

import pandas as pd

KELAS = ["Optimal", "Perlu_Nutrisi", "Perlu_Koreksi_pH", "Air_Kurang"]


def buat_baris(kelas):
    if kelas == "Optimal":
        return dict(
            suhu=round(random.uniform(24.0, 29.5), 1),
            hum=round(random.uniform(50.0, 68.0), 0),
            jarak=round(random.uniform(110.0, 175.0), 0),
            ph=round(random.uniform(5.55, 6.15), 2),
            ppm=round(random.uniform(580.0, 820.0), 0),
        )
    if kelas == "Perlu_Nutrisi":
        return dict(
            suhu=round(random.uniform(24.5, 30.5), 1),
            hum=round(random.uniform(50.0, 70.0), 0),
            jarak=round(random.uniform(115.0, 178.0), 0),
            ph=round(random.uniform(5.55, 6.15), 2),
            ppm=round(random.uniform(320.0, 545.0), 0),
        )
    if kelas == "Perlu_Koreksi_pH":
        ph_val = random.choice([random.uniform(4.4, 5.4), random.uniform(6.3, 7.6)])
        return dict(
            suhu=round(random.uniform(24.5, 31.0), 1),
            hum=round(random.uniform(50.0, 72.0), 0),
            jarak=round(random.uniform(115.0, 180.0), 0),
            ph=round(ph_val, 2),
            ppm=round(random.uniform(570.0, 830.0), 0),
        )
    # Air_Kurang
    return dict(
        suhu=round(random.uniform(25.0, 32.0), 1),
        hum=round(random.uniform(48.0, 72.0), 0),
        jarak=round(random.uniform(195.0, 245.0), 0),
        ph=round(random.uniform(5.3, 6.5), 2),
        ppm=round(random.uniform(500.0, 860.0), 0),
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
