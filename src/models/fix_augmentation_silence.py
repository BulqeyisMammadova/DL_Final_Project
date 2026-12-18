import json
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf

from src.models.noise_augmentation import mix_at_snr

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/d0_augmentation/plan"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    archive = OUT / "before_silence_fix"

    plan = pd.read_csv(
        archive / "augmentation_plan.csv"
    )

    errors = pd.read_csv(
        archive / "audio_errors.csv"
    )

    original = plan.copy(deep=True)
    corrections = []

    assert len(errors) == 4
    assert errors.file_id.is_unique
    assert set(errors.error) == {"Silent noise"}

    for error in errors.itertuples(index=False):
        matches = plan.index[
            plan.file_id == error.file_id
        ]

        assert len(matches) == 1

        idx = matches[0]
        row = plan.loc[idx]

        assert row.augmented == 1
        assert row.noise_id == error.noise_id

        signal, sr = sf.read(
            ROOT / row.path,
            dtype="float32"
        )

        noise, nsr = sf.read(
            ROOT / row.noise_path,
            dtype="float32"
        )

        assert sr == nsr == 16000

        old_seed = int(row.mix_seed)

        for attempt in range(1, 101):
            new_seed = (old_seed + attempt) % (2**32)

            try:
                mixed, meta = mix_at_snr(
                    signal,
                    noise,
                    float(row.snr_db),
                    np.random.default_rng(new_seed)
                )

            except ValueError as exc:
                if str(exc) == "Silent noise":
                    continue
                raise

            plan.at[idx, "mix_seed"] = new_seed

            corrections.append({
                "file_id": row.file_id,
                "noise_id": row.noise_id,
                "environment": row.environment,
                "snr_db": int(row.snr_db),
                "old_mix_seed": old_seed,
                "new_mix_seed": new_seed,
                "attempts": attempt,
                "actual_snr_db": meta["actual_snr_db"],
                "reason": "silent_noise_segment",
            })

            print(
                f"{row.file_id}: "
                f"{old_seed} -> {new_seed} | "
                f"attempts={attempt} | PASS"
            )

            break

        else:
            raise RuntimeError(
                f"No valid segment: {row.file_id}"
            )

    assert len(corrections) == 4

    assert original.drop(
        columns=["mix_seed"]
    ).equals(
        plan.drop(columns=["mix_seed"])
    )

    assert len(plan) == 3842
    assert plan.augmented.sum() == 1921

    plan_path = OUT / "augmentation_plan.csv"

    plan.to_csv(plan_path, index=False)

    pd.DataFrame(corrections).to_csv(
        OUT / "silence_corrections.csv",
        index=False
    )

    metadata = json.loads(
        (archive / "metadata.json").read_text()
    )

    metadata.update({
        "original_plan_sha256": metadata["plan_sha256"],
        "plan_sha256": sha256(plan_path),
        "silence_corrections": len(corrections),
        "silence_policy": "increment_mix_seed_until_valid",
    })

    (OUT / "metadata.json").write_text(
        json.dumps(metadata, indent=2)
    )

    print("\nALL FOUR CORRECTIONS PASSED")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
