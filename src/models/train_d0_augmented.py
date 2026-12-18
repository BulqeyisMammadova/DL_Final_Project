import argparse
import hashlib
import json
from pathlib import Path

import torch
import pandas as pd

from src.models.train_d0 import (
    train,
    save_val_predictions,
)

ROOT = Path(__file__).resolve().parents[2]

W3_ROOT = Path(
    "/data/teams/team13/homesound_w3_296c877"
)

CACHE = (
    W3_ROOT / "data/features/yamnet/5class-v1/"
    "full-37be1043a54b6109"
)

BASELINE = (
    W3_ROOT / "runs/d0/full-37be1043a54b6109"
)

OUT = ROOT / "runs/d0_augmentation"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--seeds",
        nargs="+",
        type=int,
        default=[17, 42, 2026]
    )

    parser.add_argument(
        "--resume",
        action="store_true"
    )

    args = parser.parse_args()

    torch.set_num_threads(2)

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required")

    device = torch.device("cuda")

    print("GPU:", torch.cuda.get_device_name(0))

    embedding_path = OUT / "embeddings/train.pt"

    metadata = json.loads(
        (OUT / "embeddings/metadata.json").read_text()
    )

    assert sha256(embedding_path) == metadata[
        "embedding_sha256"
    ]

    assert sha256(CACHE / "train.pt") == metadata[
        "clean_cache_sha256"
    ]

    assert sha256(
        OUT / "plan/augmentation_plan.csv"
    ) == metadata["plan_sha256"]

    train_clips = torch.load(
        embedding_path,
        map_location="cpu",
        weights_only=True
    )

    val_clips = torch.load(
        CACHE / "val.pt",
        map_location="cpu",
        weights_only=True
    )

    assert len(train_clips) == 3842
    assert len(val_clips) == 687

    manifest = pd.read_csv(
        ROOT / "manifest/data_manifest.csv"
    )

    for clips, split in [
        (train_clips, "train"),
        (val_clips, "val")
    ]:
        rows = manifest[
            manifest.split == split
        ]

        assert len(clips) == len(rows)

        assert [c["file_id"] for c in clips] == (
            rows.file_id.tolist()
        )

        assert [c["label_id"] for c in clips] == (
            rows.label_id.tolist()
        )

        for clip in clips:
            assert clip["split"] == split
            assert clip["P"] > 0

            assert clip["embeddings"].shape == (
                clip["P"], 1024
            )

            assert torch.isfinite(
                clip["embeddings"]
            ).all()

    assert not (
        {c["file_id"] for c in train_clips}
        & {c["file_id"] for c in val_clips}
    )

    clips = {"train": train_clips, "val": val_clips}

    print("Train clips:", len(train_clips))
    print("Validation clips:", len(val_clips))
    print("DATA VALIDATION PASSED")

    for seed in args.seeds:

        candidates = list(
            BASELINE.glob(f"seed-{seed}-*/config.json")
        )

        assert len(candidates) == 1, candidates

        baseline_config = json.loads(
            candidates[0].read_text()
        )

        assert baseline_config["seed"] == seed

        assert baseline_config["epochs"] == 30
        assert baseline_config["patience"] == 5
        assert baseline_config["batch_size"] == 32
        assert baseline_config["lr"] == 0.001

        assert sha256(
            ROOT / "src/models/train_d0.py"
        ) == baseline_config["trainer_sha256"]

        assert sha256(
            ROOT / "src/models/mean_mlp.py"
        ) == baseline_config["mlp_sha256"]

        config = dict(baseline_config)

        config.update({
            "experiment": "D0_noise_augmentation",
            "augmentation_ratio": 0.5,
            "augmentation_seed": 42,
            "augmentation_plan_sha256": metadata[
                "plan_sha256"
            ],
            "augmented_embedding_sha256": metadata[
                "embedding_sha256"
            ],
            "validation_cache_sha256": sha256(
                CACHE / "val.pt"
            ),
            "baseline_config_path": str(candidates[0]),
        })

        folder = OUT / f"seed-{seed}"

        folder.mkdir(
            parents=True,
            exist_ok=True
        )

        config_path = folder / "config.json"

        if config_path.exists():
            previous = json.loads(
                config_path.read_text()
            )

            if previous != config:
                raise RuntimeError(
                    "Existing config differs"
                )

            if not args.resume:
                raise RuntimeError(
                    "Run already exists; use --resume"
                )

        else:
            config_path.write_text(
                json.dumps(config, indent=2)
            )

        print("\n" + "=" * 60)
        print("TRAINING SEED:", seed)
        print("=" * 60, flush=True)

        train(
            clips,
            config,
            device,
            folder,
            args.resume
        )

        save_val_predictions(
            folder,
            val_clips,
            device
        )

        print(
            f"SEED {seed} COMPLETED",
            flush=True
        )

    print("\nALL D0 AUGMENTED RUNS COMPLETED")


if __name__ == "__main__":
    main()
