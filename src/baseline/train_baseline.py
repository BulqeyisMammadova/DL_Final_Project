# src/baseline/train_baseline.py
# Məqsəd: B0 baseline = MFCC (80 rəqəm) + StandardScaler + Logistic Regression.
#         Model train-də öyrənir, validation-da yoxlanır. TEST-ə TOXUNULMUR.
#
# İşə salma:
#   python src/baseline/train_baseline.py              # adi
#   python src/baseline/train_baseline.py --balanced   # class weighting ilə
# Nəticə: runs/baseline/<ad>/
#   metrics.json          bütün rəqəmlər + run məlumatı (commit, manifest hash, vaxt)
#   predictions_val.csv   hər səs üçün təxmin və ehtimallar (W2-nin ortaq eval kodu üçün)
#   confusion_matrix.png  hansı sinif hansı ilə qarışır
#   model.joblib          öyrədilmiş model

import os
import json
import time
import hashlib
import argparse
import subprocess
import numpy as np
import pandas as pd
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (f1_score, classification_report,
                             confusion_matrix, ConfusionMatrixDisplay)

SEED = 42
FEATURES = "data/processed/mfcc_features.npz"
MANIFEST = "manifest/data_manifest.csv"

parser = argparse.ArgumentParser()
parser.add_argument("--balanced", action="store_true",
                    help="kiçik siniflərə daha çox çəki ver")
args = parser.parse_args()
run_name = "B0_mfcc_logreg_balanced" if args.balanced else "B0_mfcc_logreg"
OUT = f"runs/baseline/{run_name}"
os.makedirs(OUT, exist_ok=True)
t0 = time.time()

# --- Hissə 1: Datanı oxu ---
with open("configs/class_map.json") as f:
    class_map = json.load(f)
class_names = [n for n, _ in sorted(class_map.items(), key=lambda kv: kv[1])]
labels = list(range(len(class_names)))

d = np.load(FEATURES)
X, y, split, file_id = d["X"], d["label_id"], d["split"], d["file_id"]
train, val = split == "train", split == "val"
print(f"Siniflər: {class_names}")
print(f"train: {train.sum()}  val: {val.sum()}  (test istifadə olunmur)")

# --- Hissə 2: Model (scaler yalnız train-də öyrənir) ---
model = make_pipeline(
    StandardScaler(),
    LogisticRegression(max_iter=2000, random_state=SEED,
                       class_weight="balanced" if args.balanced else None),
)
model.fit(X[train], y[train])

# --- Hissə 3: Validation-da yoxla ---
proba = model.predict_proba(X[val])
pred = model.classes_[proba.argmax(axis=1)]
macro_f1 = f1_score(y[val], pred, labels=labels, average="macro", zero_division=0)
report = classification_report(y[val], pred, labels=labels, target_names=class_names,
                               digits=3, output_dict=True, zero_division=0)
print(f"\nMacro-F1 (val): {macro_f1:.3f}\n")
print(classification_report(y[val], pred, labels=labels, target_names=class_names,
                            digits=3, zero_division=0))

# Prediction faylı (W2 üçün)
pr = pd.DataFrame({"file_id": file_id[val], "split": "val",
                   "true_id": y[val], "pred_id": pred})
for i, c in enumerate(model.classes_):
    pr[f"p_{class_names[c]}"] = proba[:, i].round(5)
pr.to_csv(f"{OUT}/predictions_val.csv", index=False)

# Mənbəyə görə recall: model mənbəni (məs. telefon yazısını) tanıyırmı?
m = pd.read_csv(MANIFEST, usecols=["file_id", "source"])
pr = pr.merge(m, on="file_id", how="left")
pr["ok"] = pr["true_id"] == pr["pred_id"]
by_source = (pr[pr["true_id"] != 0]
             .groupby([pr["true_id"].map(dict(enumerate(class_names))), "source"])["ok"]
             .agg(["mean", "size"]).round(3)
             .rename_axis(["sinif", "source"]))
print("Hədəf siniflərdə mənbəyə görə recall (val):")
print(by_source.to_string())

# --- Hissə 4: Nəticələri yadda saxla ---
cm = confusion_matrix(y[val], pred, labels=labels)
ConfusionMatrixDisplay(cm, display_labels=class_names).plot(cmap="Blues", colorbar=False)
plt.title(f"{run_name} — validation")
plt.tight_layout()
plt.savefig(f"{OUT}/confusion_matrix.png", dpi=150)
joblib.dump(model, f"{OUT}/model.joblib")

def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"

with open(MANIFEST, "rb") as f:
    manifest_hash = hashlib.sha256(f.read()).hexdigest()[:12]

metrics = {
    "run_id": f"{run_name}_{time.strftime('%Y%m%d-%H%M%S')}",
    "commit": git_commit(),
    "manifest_sha256_12": manifest_hash,
    "class_map": class_map,
    "features": "MFCC 40 (mean+std = 80), sr=16000, n_fft=400, hop=160",
    "model": "StandardScaler + LogisticRegression(max_iter=2000)",
    "class_weight": "balanced" if args.balanced else None,
    "seed": SEED,
    "n_train": int(train.sum()),
    "n_val": int(val.sum()),
    "runtime_s": round(time.time() - t0, 1),
    "val_macro_f1": round(float(macro_f1), 4),
    "val_per_class": {c: {k: round(v, 4) for k, v in report[c].items()} for c in class_names},
    "val_confusion_matrix": cm.tolist(),
    "val_recall_by_source": {f"{a}/{b}": {"recall": float(r["mean"]), "n": int(r["size"])}
                             for (a, b), r in by_source.iterrows()},
}
with open(f"{OUT}/metrics.json", "w") as f:
    json.dump(metrics, f, indent=2, ensure_ascii=False)
print(f"\nYazıldı: {OUT}/ (metrics.json, predictions_val.csv, confusion_matrix.png, model.joblib)")
