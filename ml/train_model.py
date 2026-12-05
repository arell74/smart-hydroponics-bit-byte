"""
train_model.py
Melatih model klasifikasi kondisi hidroponik (Normal/Waspada/Kritis) dari
dataset berlabel, lalu menyimpan model + laporan evaluasi untuk laporan.

Pemakaian:
    pip install scikit-learn pandas matplotlib joblib
    python train_model.py --data dataset_berlabel.csv
"""
import argparse
import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split

FITUR = ["suhu", "hum", "jarak", "ph", "ppm"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset_berlabel.csv")
    ap.add_argument("--model_out", default="model_hidroponik.pkl")
    args = ap.parse_args()

    df = pd.read_csv(args.data).dropna(subset=FITUR + ["label"])
    print(f"Total baris dipakai untuk training: {len(df)}")
    if len(df) < 150:
        print(
            "PERINGATAN: dataset di bawah 150 baris, belum memenuhi syarat "
            "minimal panduan study case."
        )

    X = df[FITUR]
    y = df["label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    model = RandomForestClassifier(n_estimators=200, random_state=42)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    acc = accuracy_score(y_test, y_pred)
    prec, rec, f1, _ = precision_recall_fscore_support(
        y_test, y_pred, average="weighted", zero_division=0
    )

    print(f"\nAccuracy : {acc:.3f}")
    print(f"Precision: {prec:.3f}")
    print(f"Recall   : {rec:.3f}")
    print(f"F1-score : {f1:.3f}\n")
    print(classification_report(y_test, y_pred, zero_division=0))

    labels_order = sorted(y.unique())
    cm = confusion_matrix(y_test, y_pred, labels=labels_order)

    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels_order))); ax.set_xticklabels(labels_order)
    ax.set_yticks(range(len(labels_order))); ax.set_yticklabels(labels_order)
    ax.set_xlabel("Prediksi"); ax.set_ylabel("Aktual")
    ax.set_title("Confusion Matrix")
    for i in range(len(labels_order)):
        for j in range(len(labels_order)):
            ax.text(j, i, cm[i, j], ha="center", va="center")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig("confusion_matrix.png", dpi=150)
    plt.close(fig)
    print("Confusion matrix disimpan ke confusion_matrix.png")

    joblib.dump(
        {"model": model, "fitur": FITUR, "kelas": list(model.classes_)},
        args.model_out,
    )
    print(f"Model disimpan ke {args.model_out}")

    with open("evaluasi_model.json", "w") as f:
        json.dump(
            {
                "accuracy": acc, "precision": prec, "recall": rec, "f1": f1,
                "n_train": len(X_train), "n_test": len(X_test),
                "confusion_matrix": cm.tolist(), "labels": labels_order,
            },
            f, indent=2,
        )
    print("Ringkasan metrik disimpan ke evaluasi_model.json (untuk laporan)")


if __name__ == "__main__":
    main()
