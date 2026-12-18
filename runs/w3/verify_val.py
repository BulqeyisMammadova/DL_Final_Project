"""Audit HomeSound W3 jobs 171, 214, 215 offline. Python 3.10+, standard library only."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = "full-37be1043a54b6109"
VAL = HERE / "robust_val_215"
SELECTION = HERE / "selection_171_214"
CLASSES = ("other", "door_knock", "doorbell", "alarm", "baby_cry")
CONDITIONS = ("clean", "snr20", "snr10", "snr0", "noise_only")
SEEDS = (17, 42, 2026)
FAMILIES = ("D0", "D1")
HEADS = [f"{family}_seed{seed}" for family in FAMILIES for seed in SEEDS]
MODELS = ["C0_seed42", *HEADS, "D0_ensemble", "D1_ensemble", "blend", "knock", "free"]
GATES = {"knock": [0, .70, 0, 0, 0], "free": [0, .70, 0, .80, .75]}
COUNT = [542, 39, 31, 21, 54]


def require(ok, what):
    if not ok:
        raise ValueError(what)


def normal(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def metadata(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def indexed(path, ids):
    rows = table(path)
    items = {r["file_id"]: r for r in rows}
    require(len(rows) == len(items) and items.keys() == ids, f"Unexpected IDs in {path}")
    return items


def probability(row):
    values = [float(row["p_" + name]) for name in CLASSES]
    require(all(0 <= p <= 1 for p in values) and abs(sum(values) - 1) < 1e-5, row["file_id"])
    return values


def close(a, b):
    return all(abs(x - y) < 1e-10 for x, y in zip(a, b, strict=True))


def check_inputs():
    protocol = metadata(VAL / "protocol.json")
    require(protocol["split"] == "val" and protocol["n"] == 2782 and protocol["job"] == "215"
            and protocol["test_evaluated"] is False and not protocol["retraining"], "Protocol mismatch")
    require(protocol["rules"] == GATES and protocol["blend"] == {"D0": .1, "D1": .9}
            and protocol["classes"] == list(CLASSES) and protocol["seeds"] == list(SEEDS), "Rule mismatch")
    archives = metadata(VAL / "source_archives.json")
    for name, expected in archives["files_from_job_215"].items():
        data = normal(VAL / name)
        if archives["file_line_endings"][name] == "CRLF":
            data = data.replace(b"\n", b"\r\n")
        require(sha(data) == expected, f"Original job 215 file differs: {name}")
    require(sha(normal(VAL / "robust_val.csv")) == protocol["robust_manifest_sha256"], "Mix manifest")
    require(sha(normal(VAL / "C0_seed42/predictions_robust_val.csv")) == protocol["C0_csv_sha256"], "C0 source")
    require(sha(normal(VAL / "reproduce/score_robust.py")) == protocol["score_sha256"], "Scorer source")
    d0meta = metadata(HERE.parent / "d0" / RUN / "metadata.json")
    require(d0meta["weights_sha256"] == protocol["yamnet_sha256"] and
            d0meta["manifest_sha256"] == protocol["source_sha256"]["manifest/data_manifest.csv"], "D0 source")
    source = metadata(SELECTION / "inputs.json")
    for name, expected in source["files"].items():
        if name == "D1_val.zip":
            require(archives[name] == expected, "D1 archive")
        else:
            require(sha(normal(HERE.parents[1] / name)) == expected, name)
    require(sha(normal(SELECTION / "val_scores.csv")) == source["val_scores_sha256"], "Selection table")
    manifest = table(VAL / "robust_val.csv")
    ids = {r["file_id"] for r in manifest}
    require(len(ids) == len(manifest) == 2782, "ID count")
    bins = {c: [r for r in manifest if r["condition"] == c] for c in CONDITIONS}
    clean = {r["file_id"]: r for r in bins["clean"]}
    backgrounds = {r["noise_id"]: r for r in bins["noise_only"]}
    require(len(clean) == 687 and len(backgrounds) == 34, "Base clip counts")
    for cond, rows in bins.items():
        expect = [34, 0, 0, 0, 0] if cond == "noise_only" else COUNT
        require(Counter(int(r["label_id"]) for r in rows) == Counter(dict(enumerate(expect))), cond)
        if cond != "noise_only":
            require({r["orig_file_id"] for r in rows} == clean.keys(), "Missing paired clip")
        for r in rows:
            require(r["split"] == "val" and float(r["duration_s"]) > 0
                    and CLASSES[int(r["label_id"])] == r["label"], r["file_id"])
            if cond.startswith("snr"):
                require(float(r["snr_db"]) == int(cond[3:]) and r["noise_id"] in backgrounds
                        and backgrounds[r["noise_id"]]["environment"] == r["environment"]
                        and r["label_id"] == clean[r["orig_file_id"]]["label_id"], r["file_id"])
    hashes = table(VAL / "input_sha256.csv")
    names = {Path(r["path"]).name for r in [*clean.values(), *backgrounds.values()]}
    require(len(hashes) == len(names) == 721 and {r["file"] for r in hashes} == names, "Input file coverage")
    predictions = {m: indexed(VAL / m / "predictions_robust_val.csv", ids) for m in MODELS}
    for r in manifest:
        fid = r["file_id"]
        p = {m: probability(predictions[m][fid]) for m in MODELS}
        for family in FAMILIES:
            avg = [sum(p[f"{family}_seed{s}"][i] for s in SEEDS) / 3 for i in range(5)]
            require(close(avg, p[family + "_ensemble"]), "Seed mean " + fid)
        mix = [.1 * a + .9 * b for a, b in zip(p["D0_ensemble"], p["D1_ensemble"])]
        for model in MODELS:
            pred = predictions[model][fid]
            require(pred["split"] == "val" and pred["true_id"] == r["label_id"], "Label " + fid)
            if model in ("blend", "free", "knock"):
                require(close(mix, p[model]), "Blend " + fid)
            top = p[model].index(max(p[model]))
            selected = 0 if model in GATES and p[model][top] < GATES[model][top] else top
            require(selected == int(pred["pred_id"]), f"Decision {model} {fid}")
    for family in FAMILIES:
        for seed in SEEDS:
            model = f"{family}_seed{seed}"
            folder = HERE.parent / family.lower() / RUN
            paths = list(folder.glob(f"seed-{seed}-*/predictions_val.csv")) if family == "D0" else [
                folder / f"seed-{seed}/predictions_val.csv"]
            require(len(paths) == 1, model)
            ref = indexed(paths[0], clean.keys())
            for fid, r in ref.items():
                q = predictions[model][fid]
                require(r["true_id"] == q["true_id"] and r["pred_id"] == q["pred_id"]
                        and r["split"] == "val" and close(probability(r), probability(q)), f"{model} {fid}")
    for model in GATES:
        for fid, row in indexed(SELECTION / "results" / f"predictions_val_{model}.csv", clean.keys()).items():
            require(row["pred_id"] == predictions[model][fid]["pred_id"] and
                    close(probability(row), probability(predictions[model][fid])), "Selection " + fid)
    return bins, {m: {k: int(r["pred_id"]) for k, r in data.items()} for m, data in predictions.items()}


def ratio(a, b):
    return a / b if b else 0.0


def calculate(rows, pred):
    cm = [[0] * 5 for _ in CLASSES]
    for row in rows:
        cm[int(row["label_id"])][pred[row["file_id"]]] += 1
    stats = []
    for i, name in enumerate(CLASSES):
        tp = cm[i][i]
        n = sum(cm[i])
        predicted = sum(line[i] for line in cm)
        stats.append(dict(label=name, support=n, tp=tp, fp=predicted-tp, fn=n-tp,
                          precision=ratio(tp, predicted), recall=ratio(tp, n), f1=ratio(2*tp, n+predicted)))
    n = len(rows)
    hits = sum(c["tp"] for c in stats[1:])
    events = n - sum(cm[0])
    seconds = math.fsum(float(r["duration_s"]) for r in rows if r["label_id"] == "0")
    false = sum(cm[0][1:])
    out = dict(n=n, correct=hits + cm[0][0], accuracy=(hits+cm[0][0])/n,
               macro_f1_exact=sum(r["f1"] for r in stats)/5 if events else "",
               target_correct=hits, target_total=events, event_recall=hits/events if events else "",
               false_alerts=false, background_hours=seconds/3600, fa_per_hour=3600*false/seconds if seconds else "",
               knock_hits=cm[1][1], bell_hits=cm[2][2], alarm_hits=cm[3][3], cry_hits=cm[4][4])
    return out, cm, stats


def compute():
    bins, pred = check_inputs()
    summary = table(VAL / "summary.csv")
    official = {(r["model"], r["condition"]): r for r in summary}
    require(len(official) == len(summary) == 60, "Summary count")
    env_ref = metadata(VAL / "noise_by_environment.json")
    metrics, perclass, matrices, env, edits, errors, runs, epochs = [], [], [], [], [], [], [], []
    lookup = {}
    for m in MODELS:
        for c, rows in bins.items():
            scores, cm, stats = calculate(rows, pred[m])
            lookup[m, c] = scores
            check = official[m, c]
            values = dict(scores, macro_f1=scores["macro_f1_exact"])
            for i in range(1, 5):
                values["recall_" + CLASSES[i]] = stats[i]["recall"] if c != "noise_only" else ""
            for key, raw in check.items():
                if key in ("model", "condition"):
                    continue
                actual = values[key]
                tol = .0050001 if key == "fa_per_hour" else (.0005001 if key.startswith("recall_") or
                        key in ("event_recall","macro_f1","background_hours") else 1e-10)
                require((raw == "" and actual == "") or (raw != "" and actual != "" and
                        abs(float(raw) - actual) < tol), f"{m} {c} {key} {raw} vs {actual}")
            metrics.append(dict(model=m, condition=c, **scores))
            for i, item in enumerate(stats):
                matrices.append(dict(model=m, condition=c, actual=CLASSES[i], **dict(zip(CLASSES, cm[i]))))
                if c != "noise_only":
                    perclass.append(dict(model=m, condition=c, **item))
        for ref in env_ref[m]:
            label = ref["environment"]
            subset = [r for r in bins["noise_only"] if r["environment"] == label]
            scores = calculate(subset, pred[m])[0]
            require(scores["n"] == ref["clips"] and scores["false_alerts"] == ref["false_alerts"] and
                    abs(scores["fa_per_hour"] - ref["fa_per_hour"]) < .0050001, "Background mismatch")
        for c, rows in bins.items():
            if c == "clean":
                continue
            for name in sorted({r["environment"] for r in rows}):
                subset = [r for r in rows if r["environment"] == name]
                env.append(dict(model=m, condition=c, environment=name, **calculate(subset, pred[m])[0]))
    for r in table(VAL / "paired_seed42.csv"):
        c = r["condition"]
        require(r["seed"] == "42", "Paired seed")
        for prefix in ("C0", "D0", "D1"):
            for key in ("macro_f1_exact", "false_alerts", "event_recall", "fa_per_hour"):
                require(r[prefix + "_" + key] == official[prefix + "_seed42", c][key], prefix + " " + c)
            if c != "noise_only" and prefix != "C0":
                delta = 100 * (lookup[prefix + "_seed42", c]["macro_f1_exact"] - lookup["C0_seed42", c]["macro_f1_exact"])
                require(abs(delta - float(r[prefix + "_minus_C0_pp"])) < .000051, "Paired difference")
    for c, rows in bins.items():
        for r in rows:
            fid = r["file_id"]
            predictions = {m: CLASSES[pred[m][fid]] for m in MODELS}
            flags = {m: predictions[m] for m in ["D0_ensemble", "D1_ensemble", "blend", "knock", "free"]}
            if any(v != r["label"] for v in flags.values()):
                errors.append(dict(file_id=fid, orig_file_id=r["orig_file_id"], condition=c,
                                   environment=r["environment"], noise_id=r["noise_id"], actual=r["label"], **flags))
            if predictions["knock"] != predictions["free"]:
                edits.append(dict(file_id=fid, condition=c, actual=r["label"], **flags))
    for family in FAMILIES:
        for c in CONDITIONS:
            for key in ["macro_f1_exact", "accuracy", "event_recall", "false_alerts"]:
                vals = [lookup[f"{family}_seed{s}", c][key] for s in SEEDS]
                if "" not in vals:
                    runs.append(dict(family=family, condition=c, metric=key, seed17=vals[0], seed42=vals[1],
                                     seed2026=vals[2], mean=statistics.mean(vals), sample_sd=statistics.stdev(vals),
                                     ensemble=lookup[family + "_ensemble", c][key]))
    for seed in SEEDS:
        folder = HERE.parent / "d1" / RUN / f"seed-{seed}"
        rec = metadata(folder / "metrics.json")
        conf = metadata(folder / "config.json")
        require(conf["seed"] == seed and conf["model"] == "MeanMaxMLP" and conf["dims"] == [2048,256,5]
                and conf["script_sha256"] == sha(normal(HERE.parents[1] / "src/models/train_d1.py"))
                and conf["cache_sha256"]["val"] == metadata(VAL / "protocol.json")["val_sha256"], "D1 config")
        best = max(rec["epochs"], key=lambda e: e["val"]["macro_f1"])
        require(best["epoch"] == rec["best_epoch"] and abs(best["val"]["macro_f1"] -
                lookup[f"D1_seed{seed}", "clean"]["macro_f1_exact"]) < 1e-10, f"Epoch {seed}")
        for e in rec["epochs"]:
            cols = {f"{s}_{k}": e[s][k] for s in ["train","val"] for k in ["loss","macro_f1","accuracy"]}
            epochs.append(dict(seed=seed, epoch=e["epoch"], best=int(e["epoch"] == best["epoch"]), **cols))
    return dict(metrics=metrics, per_class=perclass, confusion=matrices, environments=env,
                seed_statistics=runs, d1_epochs=epochs, changed_knock_free=edits, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Write derived CSVs to this directory.")
    args = parser.parse_args()
    result = compute()
    if args.export:
        args.export.mkdir(parents=True, exist_ok=True)
        for name, rows in result.items():
            with (args.export / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    print("OK | validation only | 12 x 2,782 = 33,384 predictions | 60 summary rows")
    for m in ["C0_seed42", "D0_seed42", "D0_ensemble", "D1_ensemble", "blend", "knock", "free"]:
        data = [r for r in result["metrics"] if r["model"] == m]
        print(m, "F1 (clean, 20, 10, 0 dB)", *(f'{r["macro_f1_exact"]:.2%}' for r in data[:4]),
              "noise_only", data[4]["false_alerts"], "of 34")


if __name__ == "__main__":
    main()
