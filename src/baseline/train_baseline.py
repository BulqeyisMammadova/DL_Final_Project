# Məqsəd: MFCC (80 rəqəm) + StandardScaler + Logistic Regression baseline.
# Nəticə: runs/baseline/<ad>/  (metrics.json, confusion_matrix.png)

import os
import json
import argparse
import numpy as np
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

parser = argparse.ArgumentParser()
parser.add_argument("--balanced", action="store_true",
                    help="kiçik siniflərə daha çox çəki ver")
args = parser.parse_args()
run_name = "mfcc_logreg_balanced" if args.balanced else "mfcc_logreg"
OUT = f"runs/baseline/{run_name}"
os.makedirs(OUT, exist_ok=True)

# --- Hissə 1: Datanı oxu ---
with open("configs/class_map.json") as f:
    class_map = json.load(f)
class_names = [name for name, _ in sorted(class_map.items(), key=lambda kv: kv[1])]

d = np.load(FEATURES)
X, y, split = d["X"], d["label_id"], d["split"]

train = split == "train"
val = split == "val"
print(f"train: {train.sum()}  val: {val.sum()}  (test istifadə olunmur)")

# --- Hissə 2: Model ---
# make_pipeline: scaler + model bir "boru"dur. fit() yalnız train ilə çağırılır,
# ona görə scaler də yalnız train rəqəmlərindən öyrənir (leakage yoxdur).
model = make_pipeline(
    StandardScaler(),
    LogisticRegression(max_iter=2000, random_state=SEED,
                       class_weight="balanced" if args.balanced else None),
)
model.fit(X[train], y[train])

# --- Hissə 3: Validation-da yoxla ---
pred = model.predict(X[val])
macro_f1 = f1_score(y[val], pred, average="macro")
report = classification_report(y[val], pred, labels=range(len(class_names)),
                               target_names=class_names, digits=3,
                               output_dict=True, zero_division=0)

print(f"\nMacro-F1 (val): {macro_f1:.3f}\n")
print(classification_report(y[val], pred, labels=range(len(class_names)),
                            target_names=class_names, digits=3, zero_division=0))

# --- Hissə 4: Nəticələri yadda saxla ---
cm = confusion_matrix(y[val], pred, labels=range(len(class_names)))
ConfusionMatrixDisplay(cm, display_labels=class_names).plot(cmap="Blues", colorbar=False)
plt.title(f"{run_name} — validation")
plt.tight_layout()
plt.savefig(f"{OUT}/confusion_matrix.png", dpi=150)

metrics = {
    "run": run_name,
    "features": "MFCC 40 (mean+std = 80), sr=16000, n_fft=400, hop=160",
    "model": "StandardScaler + LogisticRegression",
    "class_weight": "balanced" if args.balanced else None,
    "seed": SEED,
    "n_train": int(train.sum()),
    "n_val": int(val.sum()),
    "val_macro_f1": round(float(macro_f1), 4),
    "val_per_class": {c: {k: round(v, 4) for k, v in report[c].items()} for c in class_names},
    "val_confusion_matrix": cm.tolist(),
}
with open(f"{OUT}/metrics.json", "w") as f:
    json.dump(metrics, f, indent=2)
print(f"Yazıldı: {OUT}/metrics.json, confusion_matrix.png")
