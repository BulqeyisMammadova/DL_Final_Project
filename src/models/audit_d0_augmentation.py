import json
import hashlib
from pathlib import Path

import pandas as pd
import numpy as np
import soundfile as sf

from src.models.noise_augmentation import mix_at_snr

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/d0_augmentation/plan"


def main():
    plan_path = OUT / "augmentation_plan.csv"

    metadata = json.loads(
        (OUT / "metadata.json").read_text()
    )

    plan_hash = hashlib.sha256(
        plan_path.read_bytes()
    ).hexdigest()

    assert plan_hash == metadata["plan_sha256"]

    plan = pd.read_csv(plan_path)

    aug = plan[plan.augmented == 1]

    assert len(plan) == 3842
    assert len(aug) == 1921
    assert plan.file_id.is_unique

    noise_manifest = pd.read_csv(
        ROOT / "manifest/noise_manifest.csv"
    )

    train_noise = noise_manifest[
        noise_manifest.split == "train"
    ]

    assert len(train_noise) == 370

    noise_paths = dict(zip(
        train_noise.noise_id,
        train_noise.path
    ))

    records = []
    errors = []

    for i, row in enumerate(
        aug.itertuples(index=False), 1
    ):
        try:
            assert noise_paths[row.noise_id] == row.noise_path

            signal, sr = sf.read(
                ROOT / row.path,
                dtype="float32"
            )

            noise, nsr = sf.read(
                ROOT / row.noise_path,
                dtype="float32"
            )

            assert sr == nsr == 16000

            mixed, meta = mix_at_snr(
                signal,
                noise,
                float(row.snr_db),
                np.random.default_rng(int(row.mix_seed))
            )

            assert mixed.shape == signal.shape
            assert np.isfinite(mixed).all()
            assert np.max(np.abs(mixed)) <= 1.0

            records.append({
                "file_id": row.file_id,
                "noise_id": row.noise_id,
                "label_id": row.label_id,
                "environment": row.environment,
                "mix_seed": int(row.mix_seed),
                **meta
            })

        except Exception as exc:
            errors.append({
                "file_id": row.file_id,
                "error": repr(exc)
            })

        if i % 200 == 0:
            print(f"Checked {i}/{len(aug)}")

    results = pd.DataFrame(records)

    results.to_csv(
        OUT / "audio_audit.csv",
        index=False
    )

    summary = {
        "total": len(aug),
        "passed": len(records),
        "failed": len(errors),
        "peak_normalized": int(
            (results.normalization_gain < 1).sum()
        ) if records else 0,
        "max_snr_error_db": float(
            abs(
                results.actual_snr_db -
                results.target_snr_db
            ).max()
        ) if records else None,
        "plan_sha256": plan_hash,
        "errors": errors,
    }

    (OUT / "audio_audit_summary.json").write_text(
        json.dumps(summary, indent=2)
    )

    print(json.dumps(summary, indent=2))

    if errors:
        raise SystemExit("AUDIO AUDIT FAILED")

    print("\n1921/1921 AUDIO CHECKS PASSED")


if __name__ == "__main__":
    main()
