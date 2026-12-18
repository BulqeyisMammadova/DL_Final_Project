"""Read-only check of the saved Slurm 241 predictions, without audio or training."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
NAMES = ["other", "door_knock", "doorbell", "alarm", "baby_cry"]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def verify(folder, rule_file):
    protocol = json.loads((folder / "protocol.json").read_bytes())
    check(
        str(protocol["job"]) == "241"
        and not protocol["retrained"]
        and not protocol["test_used_for_tuning"],
        "protocol",
    )

    def digest(path, wanted):
        raw = path.read_bytes()
        check(
            wanted
            in (
                hashlib.sha256(raw).hexdigest(),
                hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
            ),
            str(path),
        )

    for name, sha in protocol["reports"].items():
        rel = Path(name).relative_to("runs/final")
        check(".." not in rel.parts, "unexpected report path")
        digest(folder / rel, sha)
    # The hardware branch may predate the official test manifest.
    manifest = folder.resolve().parents[1] / "manifest/robust_test.csv"
    if not manifest.is_file():
        manifest = ROOT / "manifest/robust_test.csv"
    check(manifest.is_file(), "Include manifest/robust_test.csv from model-training")
    digest(manifest, protocol["manifest_sha256"])
    digest(ROOT / "configs/class_map.json", protocol["files"]["configs/class_map.json"])
    digest(rule_file, protocol["files"]["configs/final_model.json"])
    rules = json.loads(rule_file.read_bytes())
    check(rules["classes"] == NAMES and rules["rule"] == "free", "class map")
    floors = np.array([rules["thresholds"][name] for name in NAMES])
    truth = pd.read_csv(manifest).set_index("file_id")
    check(truth.index.is_unique, "duplicate manifest id")
    check(len(truth) == 4623 and (truth.split == "test").all(), "split")
    report = pd.read_csv(folder / "summary.csv").set_index(["model", "condition"])
    check(report.index.is_unique and len(report) == 25, "summary")
    seeds = []
    rows = []
    for model in ["A0_seed17", "A0_seed42", "A0_seed2026", "A0_ensemble", "W3_Free"]:
        df = pd.read_csv(folder / model / "predictions_robust_test.csv").set_index(
            "file_id"
        )
        check(df.index.is_unique and set(df.index) == set(truth.index), model + " ids")
        df = df.loc[truth.index]
        check(
            (df.split == "test").all() and (df.true_id == truth.label_id).all(),
            model + " labels",
        )
        probs = df[["p_" + x for x in NAMES]].to_numpy()
        check(
            np.isfinite(probs).all() and (probs >= 0).all() and (probs <= 1).all(),
            model + " probabilities",
        )
        np.testing.assert_allclose(probs.sum(1), 1, atol=1e-5)
        best = probs.argmax(1)
        if model.startswith("A0_seed"):
            seeds.append(probs)
        elif model == "A0_ensemble":
            np.testing.assert_allclose(np.mean(seeds, axis=0), probs, atol=1e-6, rtol=0)
        else:
            best = np.where(probs.max(1) < floors[best], 0, best)
        np.testing.assert_array_equal(best, df.pred_id)
        for condition, count in protocol["conditions"].items():
            split = df[truth.condition == condition]
            y, p = split.true_id, split.pred_id
            row = report.loc[(model, condition)]
            hits = int(((p == y) & (y != 0)).sum())
            check(
                len(split) == row.n == count and (p == y).sum() == row.correct,
                model + " rows",
            )
            check(abs((p == y).mean() - row.accuracy) < 0.000001, model + " accuracy")
            check(
                ((y == 0) & (p != 0)).sum() == row.false_alerts,
                model + " false positives",
            )
            background = truth.loc[split.index[y == 0], "duration_s"].sum() / 3600
            check(abs(background - row.background_hours) < 0.00051, model + " hours")
            check(
                abs(row.false_alerts / background - row.fa_per_hour) < 0.0051,
                model + " false alerts per hour",
            )
            if condition != "noise_only":
                check(
                    abs(f1_score(y, p, average="macro") - row.macro_f1) < 0.00051,
                    model + " F1",
                )
                check(
                    abs(hits / (y != 0).sum() - row.event_recall) < 0.00051,
                    model + " recall",
                )
                for i, label in enumerate(NAMES[1:], 1):
                    check(
                        abs((p[y == i] == i).mean() - row["recall_" + label]) < 0.00051,
                        model + " " + label,
                    )
            rows.append(
                dict(
                    model=model,
                    condition=condition,
                    n=int(count),
                    correct=int(row.correct),
                    targets=hits,
                    false_alerts=int(row.false_alerts),
                    accuracy=float(row.accuracy),
                    macro_f1=None if condition == "noise_only" else float(row.macro_f1),
                    event_recall=None
                    if condition == "noise_only"
                    else float(row.event_recall),
                    false_alerts_per_hour=float(row.fa_per_hour),
                )
            )
    return dict(
        job=241,
        files=len(protocol["reports"]),
        predictions=len(truth) * 5,
        manifest_sha256=protocol["manifest_sha256"],
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, help="runs/final from model-training")
    parser.add_argument("--rules", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    results = verify(
        args.folder,
        args.rules or args.folder.resolve().parents[1] / "configs/final_model.json",
    )
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(
        "Verified",
        results["predictions"],
        "predictions,",
        len(results["rows"]),
        "summary rows",
    )
