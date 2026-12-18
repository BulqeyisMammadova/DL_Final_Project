import json
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

SEED = 42
SNR_LEVELS = [0, 10, 20]

TARGET_COUNTS = {
    0: 1537,
    1: 116,
    2: 62,
    3: 78,
    4: 128,
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    main_path = ROOT / "manifest/data_manifest.csv"
    noise_path = ROOT / "manifest/noise_manifest.csv"

    main = pd.read_csv(main_path)
    noise = pd.read_csv(noise_path)

    train = main[main.split == "train"].copy()
    train_noise = noise[noise.split == "train"].copy()

    assert len(train) == 3842
    assert len(train_noise) == 370

    assert train.file_id.is_unique
    assert train_noise.noise_id.is_unique

    nontrain_groups = set(
        main.loc[main.split != "train", "group_id"]
    ) | set(
        noise.loc[noise.split != "train", "group_id"]
    )

    assert not (
        set(train_noise.group_id) & nontrain_groups
    ), "Noise group leakage detected"

    rng = np.random.default_rng(SEED)

    selected = []

    for label_id, count in TARGET_COUNTS.items():
        candidates = sorted(
            train.loc[
                train.label_id == label_id,
                "file_id"
            ].tolist()
        )

        chosen = rng.choice(
            candidates,
            size=count,
            replace=False
        )

        selected.extend(chosen.tolist())

    selected = set(selected)

    environments = sorted(
        train_noise.environment.unique()
    )

    noise_pools = {
        env: train_noise[
            train_noise.environment == env
        ].sort_values("noise_id").reset_index(drop=True)
        for env in environments
    }

    rows = []

    for row in train.itertuples(index=False):
        augmented = row.file_id in selected

        record = {
            "file_id": row.file_id,
            "path": row.path,
            "label_id": int(row.label_id),
            "split": "train",
            "augmented": int(augmented),
            "noise_id": "",
            "noise_path": "",
            "environment": "",
            "snr_db": "",
            "mix_seed": "",
        }

        if augmented:
            env = str(rng.choice(environments))
            pool = noise_pools[env]

            n = pool.iloc[
                int(rng.integers(0, len(pool)))
            ]

            record.update({
                "noise_id": n.noise_id,
                "noise_path": n.path,
                "environment": env,
                "snr_db": int(rng.choice(SNR_LEVELS)),
                "mix_seed": int(
                    rng.integers(0, 2**32)
                ),
            })

        rows.append(record)

    plan = pd.DataFrame(rows)

    assert len(plan) == 3842
    assert plan.file_id.is_unique
    assert plan.augmented.sum() == 1921

    augmented = plan[plan.augmented == 1]

    assert set(augmented.noise_id).issubset(
        set(train_noise.noise_id)
    )

    assert (
        augmented.label_id.value_counts().to_dict()
        == TARGET_COUNTS
    )

    out = ROOT / "runs/d0_augmentation/plan"
    out.mkdir(parents=True, exist_ok=True)

    plan_path = out / "augmentation_plan.csv"

    plan.to_csv(plan_path, index=False)

    metadata = {
        "augmentation_seed": SEED,
        "augmentation_ratio": 0.5,
        "total_train": len(plan),
        "clean_train": int((plan.augmented == 0).sum()),
        "augmented_train": int(plan.augmented.sum()),
        "train_noise_pool": len(train_noise),
        "snr_levels": SNR_LEVELS,
        "manifest_sha256": sha256(main_path),
        "noise_manifest_sha256": sha256(noise_path),
        "plan_sha256": sha256(plan_path),
        "policy": "fixed_offline_stratified",
    }

    (out / "metadata.json").write_text(
        json.dumps(metadata, indent=2)
    )

    print("\nCLASS DISTRIBUTION")
    print(pd.crosstab(plan.label_id, plan.augmented))

    print("\nSNR DISTRIBUTION")
    print(augmented.snr_db.value_counts().sort_index())

    print("\nENVIRONMENT DISTRIBUTION")
    print(augmented.environment.value_counts())

    print("\nUnique noise files:",
          augmented.noise_id.nunique())

    print("\nAUGMENTATION PLAN PASSED")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
