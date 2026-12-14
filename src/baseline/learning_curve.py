# src/baseline/learning_curve.py
# Məqsəd: "alarm datasını artırsaq, B0 yaxşılaşacaqmı?" sualına cavab.
# Alarm train kliplərinin 25/50/75/100%-i ilə B0 öyrədilir (digər siniflər tam qalır),
# validation-da alarm F1/recall və macro-F1 ölçülür. Hər faiz 3 seed ilə təkrarlanır.
# Test istifadə olunmur.
#
# İşə salma: python src/baseline/learning_curve.py
# Nəticə:    runs/baseline/learning_curve_alarm/ (results.csv, learning_curve.png)

import os
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, recall_score

FEATURES = "data/processed/mfcc_features.npz"
OUT = "runs/baseline/learning_curve_alarm"
FRACTIONS = [0.25, 0.5, 0.75, 1.0]
SEEDS = [17, 42, 2026]
os.makedirs(OUT, exist_ok=True)

with open("configs/class_map.json") as f:
    class_map = json.load(f)
ALARM = class_map["alarm"]
labels = sorted(class_map.values())

d = np.load(FEATURES)
X, y, split = d["X"], d["label_id"], d["split"]
train_idx = np.where(split == "train")[0]
val = split == "val"
alarm_train = train_idx[y[train_idx] == ALARM]
rest_train = train_idx[y[train_idx] != ALARM]
print(f"Alarm train: {len(alarm_train)}  digər train: {len(rest_train)}  val: {val.sum()}")

rows = []
for frac in FRACTIONS:
    for seed in SEEDS:
        rng = np.random.RandomState(seed)
        n = max(1, int(round(frac * len(alarm_train))))
        keep = rng.choice(alarm_train, size=n, replace=False)
        idx = np.concatenate([rest_train, keep])

        model = make_pipeline(StandardScaler(),
                              LogisticRegression(max_iter=2000, random_state=seed))
        model.fit(X[idx], y[idx])
        pred = model.predict(X[val])

        f1s = f1_score(y[val], pred, labels=labels, average=None, zero_division=0)
        rows.append({
            "fraction": frac, "seed": seed, "n_alarm_train": n,
            "alarm_f1": f1s[labels.index(ALARM)],
            "alarm_recall": recall_score(y[val], pred, labels=[ALARM], average="macro", zero_division=0),
            "macro_f1": f1s.mean(),
        })
        print(f"  {int(frac * 100):3d}%  seed {seed:4d}  n={n:3d}  alarm F1={rows[-1]['alarm_f1']:.3f}")

res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/results.csv", index=False)

summary = res.groupby(["fraction", "n_alarm_train"])[["alarm_f1", "alarm_recall", "macro_f1"]].agg(["mean", "std"]).round(3)
print("\nOrtalama ± std (3 seed):")
print(summary.to_string())

s = res.groupby("n_alarm_train")[["alarm_f1", "macro_f1"]].agg(["mean", "std"])
fig, ax = plt.subplots(figsize=(6, 4))
for col, name in [("alarm_f1", "alarm F1"), ("macro_f1", "macro-F1")]:
    ax.errorbar(s.index, s[(col, "mean")], yerr=s[(col, "std")], marker="o", capsize=4, label=name)
ax.set_xlabel("alarm train klip sayı")
ax.set_ylabel("validation F1")
ax.set_title("B0 learning curve (alarm)")
ax.grid(alpha=0.3)
ax.legend()
plt.tight_layout()
plt.savefig(f"{OUT}/learning_curve.png", dpi=150)
print(f"\nYazıldı: {OUT}/results.csv, learning_curve.png")
