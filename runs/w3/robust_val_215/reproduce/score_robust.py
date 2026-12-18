# src/eval/score_robust.py
# Məqsəd: istənilən modelin (B0 / CNN / YAMNet) təxminlərini "evə yaxın" testdə qiymətləndirmək.
#   Hər şərt üçün (clean, snr20, snr10, snr0):
#     - macro-F1 (5 sinif)
#     - event recall: hədəf səslərin (knock, doorbell, alarm, baby_cry) neçə faizi düz tapıldı
#     - hər hədəf sinfin recall-u
#     - yanlış bildiriş / saat: "other" kliplərində model hədəf sinif dedisə = yanlış bildiriş
#   noise_only (yalnız fen/küçə/mətbəx/TV səsi): yanlış bildiriş / saat, mühitlərə görə də.
#
#   Plan hədəfləri: event recall >= 85%,  yanlış bildiriş <= 2 / saat.
#   Qeyd: hesablama klip səviyyəsindədir — bir klip ən çox 1 bildiriş sayılır.
#
# İşə salma:
#   python src/eval/score_robust.py --manifest manifest/robust_val.csv \
#          --pred runs/baseline/B0_mfcc_logreg/predictions_robust_val.csv
#   (istəyə görə) --threshold 0.6 : hədəf ehtimalı 0.6-dan azdırsa "other" say
# Nəticə: --pred faylının yanında robust_<split>.json və robust_<split>.csv

import os
import json
import argparse
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

TARGET_EVENT_RECALL = 0.85
TARGET_FA_PER_HOUR = 2.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--threshold", type=float, default=None)
    args = ap.parse_args()

    with open("configs/class_map.json") as f:
        class_map = json.load(f)
    class_names = [n for n, _ in sorted(class_map.items(), key=lambda kv: kv[1])]
    labels = list(range(len(class_names)))
    targets = [i for i in labels if class_names[i] != "other"]

    m = pd.read_csv(args.manifest)
    p = pd.read_csv(args.pred)

    # Validate required columns
    required_m = {
        "file_id", "label_id", "split",
        "condition", "duration_s", "environment"
    }
    required_p = {"file_id", "pred_id"}

    for name, df, required in [
        ("manifest", m, required_m),
        ("predictions", p, required_p),
    ]:
        missing_cols = required - set(df.columns)
        if missing_cols:
            raise SystemExit(
                f"ERROR: {name} missing columns: {missing_cols}"
            )

        if df.empty:
            raise SystemExit(f"ERROR: empty {name}")

        if df["file_id"].isna().any():
            raise SystemExit(f"ERROR: null file_id in {name}")

        duplicates = df["file_id"].duplicated().sum()
        if duplicates:
            raise SystemExit(
                f"ERROR: {duplicates} duplicate file_id in {name}"
            )

    # Require exact prediction coverage
    manifest_ids = set(m["file_id"])
    prediction_ids = set(p["file_id"])

    missing = manifest_ids - prediction_ids
    extra = prediction_ids - manifest_ids

    if missing or extra:
        raise SystemExit(
            f"ERROR: missing predictions={len(missing)}, "
            f"extra predictions={len(extra)}"
        )

    # Validate class IDs
    for df, col in [(m, "label_id"), (p, "pred_id")]:
        if not df[col].isin(labels).all():
            raise SystemExit(f"ERROR: invalid class IDs in {col}")

    # Validate split and duration
    if m["split"].isna().any() or m["split"].nunique() != 1:
        raise SystemExit("ERROR: manifest must contain one split")

    duration = pd.to_numeric(
        m["duration_s"], errors="coerce"
    ).to_numpy()

    if not np.isfinite(duration).all() or (duration <= 0).any():
        raise SystemExit("ERROR: invalid audio duration")

    # Check optional prediction metadata
    aligned = p.set_index("file_id").loc[m["file_id"]]

    if "true_id" in p.columns:
        if not np.array_equal(
            aligned["true_id"].to_numpy(),
            m["label_id"].to_numpy()
        ):
            raise SystemExit("ERROR: true_id mismatch")

    if "split" in p.columns:
        if not np.array_equal(
            aligned["split"].to_numpy(),
            m["split"].to_numpy()
        ):
            raise SystemExit("ERROR: split mismatch")

    # Validate probabilities when provided
    prob_cols = [f"p_{c}" for c in class_names]
    has_probs = any(c.startswith("p_") for c in p.columns)

    if args.threshold is not None:
        if not 0 <= args.threshold <= 1:
            raise SystemExit("ERROR: threshold must be in [0, 1]")
        has_probs = True

    if has_probs:
        if not set(prob_cols).issubset(p.columns):
            raise SystemExit("ERROR: missing probability columns")

        P = p[prob_cols].apply(
            pd.to_numeric, errors="coerce"
        ).to_numpy()

        if not np.isfinite(P).all():
            raise SystemExit("ERROR: non-finite probabilities")

        if (P < 0).any() or (P > 1).any():
            raise SystemExit("ERROR: probabilities outside [0, 1]")

        if not np.allclose(
            P.sum(axis=1), 1.0, atol=1e-4, rtol=0
        ):
            raise SystemExit("ERROR: probabilities do not sum to 1")

    # Enforce one-to-one merge
    d = m.merge(
        p[["file_id", "pred_id"] +
          [c for c in p.columns if c.startswith("p_")]],
        on="file_id",
        how="left",
        validate="one_to_one"
    )

    print(f"Validation passed: {len(d)} unique predictions")

    # İstəyə görə hədd: ən güclü hədəf sinfin ehtimalı həddən azdırsa -> other (0)
    if args.threshold is not None:
        P = d[[f"p_{c}" for c in class_names]].to_numpy()
        best_t = np.array(targets)[P[:, targets].argmax(axis=1)]
        best_p = P[:, targets].max(axis=1)
        d["pred_id"] = np.where(best_p >= args.threshold, best_t, 0)
    d["pred_id"] = d["pred_id"].astype(int)

    rows = []
    for cond, g in d.groupby("condition", sort=False):
        y, yp = g["label_id"].to_numpy(), g["pred_id"].to_numpy()
        other = g[g["label_id"] == 0]
        fa = int((other["pred_id"] != 0).sum())
        hours = other["duration_s"].sum() / 3600
        row = dict(condition=cond, n=len(g),
                   false_alerts=fa, background_hours=round(hours, 3),
                   fa_per_hour=round(fa / hours, 2) if hours > 0 else np.nan)
        is_t = np.isin(y, targets)
        if is_t.any():                                    # noise_only-da hədəf yoxdur
            row["macro_f1"] = round(f1_score(y, yp, labels=labels, average="macro",
                                             zero_division=0), 3)
            row["event_recall"] = round(float((yp[is_t] == y[is_t]).mean()), 3)
            for t in targets:
                sel = y == t
                row[f"recall_{class_names[t]}"] = round(float((yp[sel] == t).mean()), 3)
        rows.append(row)
    res = pd.DataFrame(rows)

    # noise_only: mühitlərə görə
    env_rows = []
    nz = d[d["condition"] == "noise_only"]
    for env, g in nz.groupby("environment"):
        h = g["duration_s"].sum() / 3600
        fa = int((g["pred_id"] != 0).sum())
        top = g.loc[g["pred_id"] != 0, "pred_id"].map(lambda i: class_names[i]).value_counts()
        env_rows.append(dict(environment=env, clips=len(g), hours=round(h, 3),
                             false_alerts=fa, fa_per_hour=round(fa / h, 2) if h else np.nan,
                             most_common_false=", ".join(f"{k}:{v}" for k, v in top.items())))
    env_res = pd.DataFrame(env_rows)

    pd.set_option("display.width", 200)
    print(f"\n=== {os.path.basename(args.pred)}"
          f"{'' if args.threshold is None else f'  (threshold {args.threshold})'} ===")
    print(res.to_string(index=False))
    if len(env_res):
        print("\nYalnız fon (noise_only), mühitlərə görə:")
        print(env_res.to_string(index=False))

    print(f"\nPlan hədəfləri: event recall >= {TARGET_EVENT_RECALL:.0%}, "
          f"yanlış bildiriş <= {TARGET_FA_PER_HOUR:g}/saat")
    for r in res.itertuples():
        er = getattr(r, "event_recall", np.nan)
        ok_r = "—" if pd.isna(er) else ("✅" if er >= TARGET_EVENT_RECALL else "❌")
        ok_f = "✅" if r.fa_per_hour <= TARGET_FA_PER_HOUR else "❌"
        er_s = "  —  " if pd.isna(er) else f"{er:.1%}"
        print(f"  {r.condition:<11} recall {er_s} {ok_r}   FA/saat {r.fa_per_hour:>6} {ok_f}")

    split = d["split"].iloc[0]
    suffix = "" if args.threshold is None else f"_t{args.threshold:g}"
    base = os.path.join(os.path.dirname(args.pred), f"robust_{split}{suffix}")
    res.to_csv(base + ".csv", index=False)
    with open(base + ".json", "w") as f:
        json.dump({"pred_file": args.pred, "manifest": args.manifest,
                   "threshold": args.threshold,
                   "by_condition": json.loads(res.to_json(orient="records")),
                   "noise_only_by_env": json.loads(env_res.to_json(orient="records"))},
                  f, indent=2, ensure_ascii=False)
    print(f"\nYazıldı: {base}.csv, {base}.json")


if __name__ == "__main__":
    main()
