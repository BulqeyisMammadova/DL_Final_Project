import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf
import torch

from src.models.noise_augmentation import mix_at_snr
from src.models.yamnet_frontend import batch_to_patches
from src.models.yamnet_encoder import YAMNetEncoder

ROOT = Path(__file__).resolve().parents[2]

CACHE = Path(
    "/data/teams/team13/homesound_w3_296c877/"
    "data/features/yamnet/5class-v1/"
    "full-37be1043a54b6109"
)

OUT = ROOT / "runs/d0_augmentation"
PLAN = OUT / "plan"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    torch.set_num_threads(2)

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required")

    device = torch.device("cuda")

    print("GPU:", torch.cuda.get_device_name(0))

    metadata = json.loads(
        (PLAN / "metadata.json").read_text()
    )

    audit = json.loads(
        (PLAN / "audio_audit_summary.json").read_text()
    )

    plan_path = PLAN / "augmentation_plan.csv"

    assert sha256(plan_path) == metadata["plan_sha256"]
    assert audit["plan_sha256"] == metadata["plan_sha256"]
    assert audit["passed"] == 1921
    assert audit["failed"] == 0

    assert sha256(
        ROOT / "manifest/data_manifest.csv"
    ) == metadata["manifest_sha256"]

    assert sha256(
        ROOT / "manifest/noise_manifest.csv"
    ) == metadata["noise_manifest_sha256"]

    plan = pd.read_csv(plan_path)

    clean = torch.load(
        CACHE / "train.pt",
        map_location="cpu",
        weights_only=True
    )

    assert len(plan) == len(clean) == 3842

    assert list(plan.file_id) == [
        c["file_id"] for c in clean
    ]

    assert list(plan.label_id) == [
        c["label_id"] for c in clean
    ]

    encoder = YAMNetEncoder().to(device).eval()

    selected = plan[plan.augmented == 1]

    if args.smoke:
        selected = selected.groupby(
            ["label_id", "snr_db"]
        ).head(1)

        assert len(selected) == 15

    result = list(clean)
    extracted = 0

    with torch.inference_mode():
        for idx, row in selected.iterrows():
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
                np.random.default_rng(
                    int(row.mix_seed)
                )
            )

            waveform = torch.from_numpy(
                mixed
            ).unsqueeze(0)

            lengths = torch.tensor(
                [len(mixed)],
                dtype=torch.long
            )

            patches, counts = batch_to_patches(
                waveform, lengths
            )

            vectors = torch.cat([
                encoder(p.to(device)).cpu()
                for p in patches.split(32)
            ])

            assert vectors.shape == (
                counts[0], 1024
            )

            assert torch.isfinite(vectors).all()
            assert counts[0] == clean[idx]["P"]

            result[idx] = {
                "file_id": row.file_id,
                "split": "train",
                "label_id": int(row.label_id),
                "P": len(vectors),
                "embeddings": vectors.clone(),
            }

            extracted += 1

            if args.smoke or extracted % 100 == 0:
                print(
                    f"Extracted {extracted}/"
                    f"{len(selected)} | "
                    f"shape={tuple(vectors.shape)}",
                    flush=True
                )

    if args.smoke:
        assert extracted == 15
        print("GPU SMOKE TEST PASSED")
        return

    assert extracted == 1921
    assert len(result) == 3842

    for idx, clip in enumerate(result):
        assert clip["file_id"] == clean[idx]["file_id"]
        assert clip["label_id"] == clean[idx]["label_id"]
        assert clip["split"] == "train"

        if plan.iloc[idx].augmented == 0:
            assert torch.equal(
                clip["embeddings"],
                clean[idx]["embeddings"]
            )

    target = OUT / "embeddings"
    target.mkdir(parents=True, exist_ok=True)

    path = target / "train.pt"
    tmp = target / "train.pt.tmp"

    torch.save(result, tmp)
    tmp.replace(path)

    summary = {
        "total_train": len(result),
        "clean_reused": 1921,
        "augmented_extracted": extracted,
        "plan_sha256": metadata["plan_sha256"],
        "embedding_sha256": sha256(path),
        "clean_cache_sha256": sha256(CACHE / "train.pt"),
        "yamnet_sha256": sha256(
            ROOT / "checkpoints/yamnet.h5"
        ),
        "frontend_sha256": sha256(
            ROOT / "src/models/yamnet_frontend.py"
        ),
        "encoder_sha256": sha256(
            ROOT / "src/models/yamnet_encoder.py"
        ),
        "torch_version": str(torch.__version__),
        "device": torch.cuda.get_device_name(0),
    }

    (target / "metadata.json").write_text(
        json.dumps(summary, indent=2)
    )

    print(json.dumps(summary, indent=2))
    print("FULL EMBEDDING EXTRACTION PASSED")


if __name__ == "__main__":
    main()
