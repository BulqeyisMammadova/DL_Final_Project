"""Evaluate precomputed HomeSound W3 validation probabilities. Python 3.10+ and NumPy."""
from pathlib import Path
import csv
import hashlib
import json
import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
CLASSES = ["other", "door_knock", "doorbell", "alarm", "baby_cry"]
SEEDS = (17, 42, 2026)
WEIGHTS = np.arange(11) / 10
LEVELS = np.array([0, *range(40, 96, 5)]) / 100
GRID = np.indices((len(LEVELS),) * 4).reshape(4, -1).T
# Tie break for identical metrics: fewer active gates, then lower total thresholds.
GRID = GRID[np.lexsort((LEVELS[GRID].sum(1), (GRID != 0).sum(1)))]
KNOCK = (GRID[:, 1:] == 0).all(1)
FAMILIES = ["knock", "event85", "free"]

def read():
    src = ROOT / "val_scores.csv"
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    metadata = json.loads((ROOT / "inputs.json").read_text(encoding="utf8"))
    if digest != metadata["val_scores_sha256"]:
        raise ValueError("Unexpected input file")
    with src.open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 687 or len({r["file_id"] for r in rows}) != 687 or any(r["split"] != "val" for r in rows):
        raise ValueError("Expected 687 distinct validation clips")
    y = np.array([int(r["label_id"]) for r in rows])
    probs = {}
    for name in ("D0", "D1"):
        arr = []
        for seed in SEEDS:
            p = np.array([[float(r[f"{name}_{seed}_p_{c}"]) for c in CLASSES] for r in rows])
            if not ((p >= 0) & (p <= 1)).all() or not np.allclose(p.sum(1), 1, rtol=0, atol=1e-5):
                raise ValueError("Invalid probabilities")
            matrix = score(y, p.argmax(1))["matrix"]
            if matrix != metadata["seeds"][name][str(seed)]["confusion_matrix"]:
                raise ValueError("Prediction and seed metrics differ")
            arr.append(p)
        probs[name] = np.mean(arr, axis=0)
    return rows, y, probs["D0"], probs["D1"]

def score(y, pred):
    m = np.bincount(y * 5 + pred, minlength=25).reshape(5, 5)
    tp = m.diagonal()
    r, c = m.sum(1), m.sum(0)
    f = 2 * tp / np.maximum(1, r + c)
    return dict(macro_f1=float(f.mean()), accuracy=float(tp.sum()/len(y)),
                event_recall=float(tp[1:].sum()/r[1:].sum()), false_alerts=int(m[0, 1:].sum()),
                knock_hits=int(tp[1]), bell_hits=int(tp[2]), alarm_hits=int(tp[3]),
                cry_hits=int(tp[4]), matrix=m.tolist(), f1=f.tolist(),
                precision=(tp/np.maximum(1,c)).tolist(), recall=(tp/np.maximum(1,r)).tolist())

def predict(d0, d1, rule):
    w, *t = rule
    p = (1 - w) * d0 + w * d1
    top = p.argmax(1)
    pred = np.where(p.max(1) < np.array([0, *t])[top], 0, top)
    return pred, p

def select(y, d0, d1):
    """Exhaustive grid via class counts. No model fitting and no labels outside this subset."""
    n = np.bincount(y, minlength=5)
    best = {}
    for w in WEIGHTS:
        p = (1 - w) * d0 + w * d1
        c = p.argmax(1)
        # Gate only the predicted class. Rejected clips go to 'other'.
        passes = p.max(1)[None, :] >= LEVELS[:, None]
        keep = (c[None, None, :] == np.arange(1, 5)[None, :, None]) & passes[:, None, :]
        def total(mask):
            counts = (keep & mask).sum(2)
            return counts[GRID, np.arange(4)]
        accepted = total(True)
        hits = total(y == c)
        hits_other = n[0] - total(y == 0).sum(1)
        f_other = 2 * hits_other / (n[0] + len(y) - accepted.sum(1))
        f_targets = 2 * hits / (n[None, 1:] + accepted)
        f = np.round((f_other + f_targets.sum(1)) / 5, 12)
        valid = hits.sum(1) >= 0.85 * n[1:].sum()
        for family, eligible in zip(FAMILIES, [KNOCK, valid, True]):
            i = np.where(eligible, f, -1).argmax()
            if family == "event85" and not valid[i]:
                continue
            t = LEVELS[GRID[i]]
            rank = (float(f[i]), -np.count_nonzero(t), -round(t.sum(), 8), -float(w))
            if family not in best or rank > best[family][0]:
                best[family] = rank, [float(w), *t.tolist()]
    if "event85" not in best:
        raise ValueError("No feasible rule for the event recall target")
    return {k: v[1] for k, v in best.items()}

def save_csv(name, rows):
    with (OUT / name).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

def compact(obj):
    return {k: v for k, v in obj.items() if not isinstance(v, list)}

def pack_rule(rule):
    return dict(zip(["d1_weight", "knock_t", "bell_t", "alarm_t", "cry_t"], rule))

def check_selection(rows, y, d0, d1):
    """Only the blend and thresholds are re-selected. D0 and D1 checkpoints stay fixed."""
    foldinfo, pooled = [], []
    g = np.array([r["group_id"] for r in rows])
    for repeat in SEEDS:
        folds = np.array([int(r[f"fold_{repeat}"]) for r in rows])
        oof = {f: np.full(len(y), -1) for f in FAMILIES}
        for i in range(5):
            b = folds == i
            a = ~b
            if set(g[a]) & set(g[b]):
                raise ValueError("Group overlap")
            for name, rule in select(y[a], d0[a], d1[a]).items():
                pred, _ = predict(d0[b], d1[b], rule)
                oof[name][b] = pred
                foldinfo.append(dict(repeat=repeat, fold=i, family=name, n_eval=int(b.sum()), **pack_rule(rule)))
        for name, pred in oof.items():
            if min(pred) < 0:
                raise ValueError("Missing fold")
            pooled.append(dict(repeat=repeat, family=name, **compact(score(y, pred))))
    save_csv("fold_rules.csv", foldinfo)
    save_csv("grouped_checks.csv", pooled)
    return pooled

def main():
    OUT.mkdir(exist_ok=True)
    rows, y, d0, d1 = read()
    rules = dict(D0=[0,0,0,0,0], D0_055=[0,.55,0,0,0], D1=[1,0,0,0,0],
                 D1_055=[1,.55,0,0,0], equal=[.5,0,0,0,0], blend=[.9,0,0,0,0])
    rules.update(select(y, d0, d1))
    results, comparison, by_class = {}, [], []
    for name, rule in rules.items():
        pred, p = predict(d0, d1, rule)
        m = score(y, pred)
        results[name] = {"rule": pack_rule(rule), **m}
        comparison.append(dict(name=name, **pack_rule(rule), **compact(m)))
        for j, label in enumerate(CLASSES):
            by_class.append(dict(name=name, label=label, n=sum(m["matrix"][j]), tp=m["matrix"][j][j],
                                 precision=m["precision"][j], recall=m["recall"][j], f1=m["f1"][j]))
        if name in FAMILIES:
            records = [dict(file_id=r["file_id"], split="val", true_id=int(y[i]), pred_id=int(pred[i]),
                            **{"p_"+c: float(p[i,j]) for j,c in enumerate(CLASSES)}) for i,r in enumerate(rows)]
            save_csv(f"predictions_val_{name}.csv", records)
        print(f"{name:10s} {m['macro_f1']:.4%}  event {m['event_recall']:.2%}  {rule}")
    save_csv("comparison.csv", comparison)
    save_csv("per_class.csv", by_class)
    pred = {name:predict(d0,d1,rules[name])[0] for name in ("D0","D1","knock","event85","free")}
    changes = [dict(file_id=row["file_id"], actual=CLASSES[y[i]], **{k:CLASSES[p[i]] for k,p in pred.items()})
               for i,row in enumerate(rows) if any(p[i]!=y[i] for p in pred.values())]
    save_csv("errors.csv", changes)
    checks = check_selection(rows, y, d0, d1)
    summary = dict(split="val", n=len(y), classes=CLASSES, seeds=SEEDS, candidates=len(GRID)*len(WEIGHTS),
                   rules=results, grouped_checks=checks)
    (OUT/"summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    for family in FAMILIES:
        a = [r["macro_f1"] for r in checks if r["family"]==family]
        print("grouped", family, f"{np.mean(a):.3%}", a)

if __name__ == "__main__":
    main()
