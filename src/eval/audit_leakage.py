import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

main = pd.read_csv(
    ROOT / "manifest/data_manifest.csv",
    dtype={"source_id": str}
)

noise = pd.read_csv(
    ROOT / "manifest/noise_manifest.csv",
    dtype={"source_id": str}
)

robust = pd.read_csv(
    ROOT / "manifest/robust_val.csv"
)

results = []


def check(name, passed, details=None):
    passed = bool(passed)

    results.append({
        "check": name,
        "passed": passed,
        "details": details
    })

    print(f"[{'PASS' if passed else 'FAIL'}] {name}")

    if details:
        print("      ", details)


def sha256_file(path):
    h = hashlib.sha256()

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)

    return h.hexdigest()


def cross_split(df, columns):
    counts = df.groupby(columns)["split"].nunique()
    return int((counts > 1).sum())


print("\n=== MAIN DATASET ===")

check("Main file IDs unique", main.file_id.is_unique)
check("Main paths unique", main.path.is_unique)
check("Main hashes unique", main.sha256.is_unique)

n = cross_split(main, ["group_id"])
check("Main group separation", n == 0, n)

n = cross_split(main, ["source", "source_id"])
check("Main source separation", n == 0, n)


print("\n=== NOISE DATASET ===")

check("Noise IDs unique", noise.noise_id.is_unique)
check("Noise paths unique", noise.path.is_unique)

n = cross_split(noise, ["group_id"])
check("Noise group separation", n == 0, n)

n = cross_split(noise, ["source", "source_id"])
check("Noise source separation", n == 0, n)


print("\n=== MAIN-NOISE OVERLAP ===")

main_sources = set(zip(main.source, main.source_id))
noise_sources = set(zip(noise.source, noise.source_id))

overlap = main_sources & noise_sources

check(
    "Main-noise source overlap",
    not overlap,
    sorted(overlap)[:10]
)

overlap = set(main.path) & set(noise.path)

check(
    "Main-noise path overlap",
    not overlap,
    sorted(overlap)[:10]
)

combined = pd.concat([main, noise], ignore_index=True)

n = cross_split(combined, ["source", "group_id"])
check("Combined group separation", n == 0, n)


print("\n=== ACTUAL AUDIO HASHES ===")

main_hashes = []
noise_hashes = []
mismatches = []
missing = []

for r in main.itertuples():
    path = ROOT / r.path

    if not path.is_file():
        missing.append(r.path)
        continue

    actual = sha256_file(path)
    main_hashes.append(actual)

    if actual.lower() != str(r.sha256).lower():
        mismatches.append(r.file_id)

for r in noise.itertuples():
    path = ROOT / r.path

    if not path.is_file():
        missing.append(r.path)
        continue

    noise_hashes.append(actual := sha256_file(path))

check("Audio files exist", not missing, missing[:10])

check(
    "Main manifest hashes match disk",
    not mismatches and len(main_hashes) == len(main),
    {
        "mismatch_count": len(mismatches),
        "examples": mismatches[:10]
    }
)

check(
    "Actual main hashes unique",
    len(main_hashes) == len(set(main_hashes))
)

check(
    "Actual noise hashes unique",
    len(noise_hashes) == len(set(noise_hashes))
)

overlap = set(main_hashes) & set(noise_hashes)

check("Main-noise hash overlap", not overlap, len(overlap))


print("\n=== ROBUST VALIDATION ===")

val_main = main[main.split == "val"]
val_noise = noise[noise.split == "val"]

check("Robust IDs unique", robust.file_id.is_unique)

check(
    "Robust validation only",
    set(robust.split) == {"val"}
)

expected_conditions = {
    "clean", "snr20", "snr10", "snr0", "noise_only"
}

check(
    "Robust conditions valid",
    set(robust.condition) == expected_conditions
)

for condition in ["clean", "snr20", "snr10", "snr0"]:
    subset = robust[robust.condition == condition]

    check(
        f"{condition}: exact validation coverage",
        len(subset) == len(val_main)
        and subset.orig_file_id.is_unique
        and set(subset.orig_file_id) == set(val_main.file_id)
    )

    expected = val_main.set_index("file_id")["label_id"]
    labels = subset.orig_file_id.map(expected)

    check(
        f"{condition}: labels match",
        labels.eq(subset.label_id).all()
    )

noisy = robust[
    robust.condition.isin(["snr20", "snr10", "snr0"])
]

check(
    "Noisy samples use validation noise only",
    noisy.noise_id.notna().all()
    and set(noisy.noise_id).issubset(set(val_noise.noise_id))
)

noise_only = robust[robust.condition == "noise_only"]

check(
    "Noise-only exact validation coverage",
    len(noise_only) == len(val_noise)
    and noise_only.noise_id.is_unique
    and set(noise_only.noise_id) == set(val_noise.noise_id)
)

check(
    "Noise-only labels are other",
    noise_only.label_id.eq(0).all()
)

missing_robust = [
    p for p in robust.path
    if not (ROOT / p).is_file()
]

check(
    "Robust audio files exist",
    not missing_robust,
    missing_robust[:10]
)


print("\n=== TRAINING MANIFEST CONSISTENCY ===")

manifest_hash = sha256_file(
    ROOT / "manifest/data_manifest.csv"
)

runs = [
    "C0_weighted_seed42",
    "C0_weighted_seed17",
    "C0_weighted_seed2026",
    "C0_extended_seed42",
    "C0_unweighted_seed42",
    "C0_sqrt_seed42"
]

for run in runs:
    path = ROOT / "runs/cnn" / run / "config.json"

    config = json.loads(path.read_text())

    check(
        f"{run}: manifest hash",
        config["manifest_sha256"] == manifest_hash
    )

    check(
        f"{run}: training split sizes",
        config["train_samples"] == len(main[main.split == "train"])
        and config["val_samples"] == len(val_main)
        and not config["smoke_test"]
    )


print("\n=== PREDICTION INTEGRITY ===")

prob_cols = [
    "p_other",
    "p_door_knock",
    "p_doorbell",
    "p_alarm",
    "p_baby_cry"
]

for run in runs:
    path = ROOT / "runs/cnn" / run / "predictions_val.csv"

    pred = pd.read_csv(path)

    expected = val_main.set_index("file_id")["label_id"]
    probs = pred[prob_cols].to_numpy()

    check(
        f"{run}: prediction coverage",
        len(pred) == len(val_main)
        and pred.file_id.is_unique
        and set(pred.file_id) == set(val_main.file_id)
    )

    check(
        f"{run}: labels and split",
        pred.file_id.map(expected).eq(pred.true_id).all()
        and pred.split.eq("val").all()
    )

    check(
        f"{run}: probabilities",
        np.isfinite(probs).all()
        and (probs >= 0).all()
        and (probs <= 1).all()
        and np.allclose(probs.sum(axis=1), 1, atol=1e-5)
        and np.array_equal(
            probs.argmax(axis=1),
            pred.pred_id.to_numpy()
        )
    )


passed = sum(r["passed"] for r in results)
failed = len(results) - passed

report = {
    "manifest_sha256": manifest_hash,
    "total_checks": len(results),
    "passed": passed,
    "failed": failed,
    "checks": results
}

out = ROOT / "docs/results/data_leakage_audit.json"
out.parent.mkdir(parents=True, exist_ok=True)

out.write_text(json.dumps(report, indent=2))

print("\n=== AUDIT SUMMARY ===")
print("Total:", len(results))
print("Passed:", passed)
print("Failed:", failed)
print("Report:", out)

raise SystemExit(1 if failed else 0)
