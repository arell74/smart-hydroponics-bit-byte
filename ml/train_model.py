"""
train_model.py
Membandingkan 4 kandidat model klasifikasi scikit-learn (Random Forest,
Decision Tree, KNN, Logistic Regression) pada dataset berlabel 4 kelas
(Optimal, Waspada_Air, Suhu_Air_Abnormal, Air_Kurang) dengan fitur sensor
suhu air (`suhu_air`) dan jarak ultrasonik tandon (`jarak`), memilih model
terbaik berdasarkan F1-Score, lalu menyimpannya dengan joblib ke
`hydroponics_model.pkl` serta menghasilkan evaluasi + Confusion Matrix.

Pemakaian:
    pip install -r ../requirements.txt
    python train_model.py --data ../data_collection/dataset_berlabel.csv
"""
import argparse
import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

FITUR_UTAMA = ["suhu_air", "jarak"]


def pilih_fitur(df):
    """Memilih fitur sensor utama (suhu_air dan jarak ultrasonik)."""
    fitur = [col for col in FITUR_UTAMA if col in df.columns]
    if not fitur:
        raise ValueError(f"Kolom fitur {FITUR_UTAMA} tidak ditemukan di dataset.")
    return fitur


def buat_kandidat():
    """Daftar 4 kandidat model sesuai spesifikasi Session 5."""
    return {
        "Random Forest": RandomForestClassifier(n_estimators=200, random_state=42),
        "Decision Tree": DecisionTreeClassifier(random_state=42),
        "KNN": Pipeline([("scaler", StandardScaler()), ("clf", KNeighborsClassifier(n_neighbors=5))]),
        "Logistic Regression": Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, random_state=42))]),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset_berlabel.csv")
    ap.add_argument("--model_out", default="hydroponics_model.pkl")
    args = ap.parse_args()

    raw_df = pd.read_csv(args.data)
    if "suhu_air" not in raw_df.columns and "suhu" in raw_df.columns:
        raw_df["suhu_air"] = raw_df["suhu"]
    fitur = pilih_fitur(raw_df)
    df = raw_df.dropna(subset=fitur + ["label"])
    print(f"Fitur yang dipakai ({len(fitur)}): {fitur}")
    print(f"Total baris dipakai untuk training: {len(df)}")
    if len(df) < 150:
        print(
            "PERINGATAN: dataset di bawah 150 baris, belum memenuhi syarat "
            "minimal panduan study case SIC Batch 8."
        )

    X = df[fitur]
    y = df["label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    hasil_kandidat = []
    best_name, best_model, best_f1, best_pred = None, None, -1.0, None

    print("\n=== Perbandingan Kandidat Model ===")
    for nama, clf in buat_kandidat().items():
        clf.fit(X_train, y_train)
        y_pred = clf.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
        prec, rec, f1, _ = precision_recall_fscore_support(
            y_test, y_pred, average="weighted", zero_division=0
        )
        hasil_kandidat.append({
            "model": nama,
            "accuracy": round(float(acc), 4),
            "precision": round(float(prec), 4),
            "recall": round(float(rec), 4),
            "f1": round(float(f1), 4),
        })
        print(f"- {nama:20s} | Acc={acc:.3f} Prec={prec:.3f} Rec={rec:.3f} F1={f1:.3f}")
        if f1 > best_f1:
            best_f1 = f1
            best_name = nama
            best_model = clf
            best_pred = y_pred

    acc = accuracy_score(y_test, best_pred)
    prec, rec, f1, _ = precision_recall_fscore_support(
        y_test, best_pred, average="weighted", zero_division=0
    )

    print(f"\nModel terbaik: {best_name} (F1={f1:.3f}, Accuracy={acc:.3f})\n")
    print(classification_report(y_test, best_pred, zero_division=0))

    labels_order = sorted(y.unique())
    cm = confusion_matrix(y_test, best_pred, labels=labels_order)

    fig, ax = plt.subplots(figsize=(6.5, 5))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels_order)))
    ax.set_xticklabels(labels_order, rotation=20, ha="right")
    ax.set_yticks(range(len(labels_order)))
    ax.set_yticklabels(labels_order)
    ax.set_xlabel("Prediksi")
    ax.set_ylabel("Aktual")
    ax.set_title(f"Confusion Matrix ({best_name})")
    for i in range(len(labels_order)):
        for j in range(len(labels_order)):
            ax.text(j, i, cm[i, j], ha="center", va="center")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig("confusion_matrix.png", dpi=150)
    plt.close(fig)
    print("Confusion matrix disimpan ke confusion_matrix.png")

    # Simpan model terbaik langsung dengan joblib sesuai spesifikasi Session 5
    joblib.dump(best_model, args.model_out)
    print(f"Model terbaik ({best_name}) disimpan ke {args.model_out}")

    with open("evaluasi_model.json", "w") as f:
        json.dump(
            {
                "best_model": best_name,
                "fitur": fitur,
                "accuracy": float(acc),
                "precision": float(prec),
                "recall": float(rec),
                "f1": float(f1),
                "n_train": len(X_train),
                "n_test": len(X_test),
                "confusion_matrix": cm.tolist(),
                "labels": labels_order,
                "kandidat": hasil_kandidat,
            },
            f,
            indent=2,
        )
    print("Ringkasan metrik disimpan ke evaluasi_model.json (untuk laporan)")


if __name__ == "__main__":
    main()
