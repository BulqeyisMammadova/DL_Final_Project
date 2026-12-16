# src/eval/predict_b0.py
# Məqsəd: B0 modeli (MFCC + LogReg) ilə istənilən manifestdəki fayllara təxmin vermək.
#         Çıxış formatı komandanın ortaq formatıdır — CNN/YAMNet də EYNİ formatı yazmalıdır:
#             file_id, split, true_id, pred_id, p_other, p_door_knock, p_doorbell, p_alarm, p_baby_cry
#
# İşə salma:
#   python src/eval/predict_b0.py --manifest manifest/robust_val.csv \
#          --out runs/baseline/B0_mfcc_logreg/predictions_robust_val.csv

import os
import sys
import json
import argparse
import joblib
import pandas as pd
from tqdm import tqdm

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from src.baseline.features import mfcc_80   # eyni xüsusiyyət funksiyası (train ilə eyni)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="runs/baseline/B0_mfcc_logreg/model.joblib")
    ap.add_argument("--split", default=None,
                    help="yalnız bu split (məs. test — YALNIZ final qiymətləndirmədə)")
    args = ap.parse_args()

    with open("configs/class_map.json") as f:
        class_map = json.load(f)
    class_names = [n for n, _ in sorted(class_map.items(), key=lambda kv: kv[1])]

    model = joblib.load(args.model)
    m = pd.read_csv(args.manifest)
    if args.split:
        m = m[m["split"] == args.split].reset_index(drop=True)
    X = [mfcc_80(p) for p in tqdm(m["path"], desc="MFCC")]
    proba = model.predict_proba(X)

    pr = pd.DataFrame({"file_id": m["file_id"], "split": m["split"],
                       "true_id": m["label_id"],
                       "pred_id": model.classes_[proba.argmax(axis=1)]})
    for i, c in enumerate(model.classes_):
        pr[f"p_{class_names[c]}"] = proba[:, i].round(5)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    pr.to_csv(args.out, index=False)
    print(f"Yazıldı: {args.out}  ({len(pr)} təxmin)")


if __name__ == "__main__":
    main()
