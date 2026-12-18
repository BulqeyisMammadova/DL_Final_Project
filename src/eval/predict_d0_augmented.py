import json
from pathlib import Path

import torch
import pandas as pd

from src.models.mean_mlp import (
    MeanMLP,
    collate_embeddings,
)

torch.set_num_threads(2)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/d0_augmentation"

CACHE = Path(
    "/data/teams/team13/W3_noise_171_214/"
    "cache_2782_eb33e8cb/robust_val.pt"
)


@torch.inference_mode()
def main():
    clips = torch.load(
        CACHE,
        map_location="cpu",
        weights_only=True
    )

    manifest = pd.read_csv(
        ROOT / "manifest/robust_val.csv"
    )

    assert len(clips) == len(manifest) == 2782

    ids = [c["file_id"] for c in clips]

    assert len(set(ids)) == 2782
    assert set(ids) == set(manifest.file_id)

    labels = manifest.set_index("file_id").label_id

    class_map = json.loads(
        (ROOT / "configs/class_map.json").read_text()
    )

    names = sorted(class_map, key=class_map.get)

    for seed in [17, 42, 2026]:
        folder = OUT / f"seed-{seed}"

        best = torch.load(
            folder / "best.pt",
            map_location="cpu",
            weights_only=True
        )

        assert best["config"]["seed"] == seed

        model = MeanMLP()
        model.load_state_dict(best["model"])
        model.eval()

        rows = []

        for start in range(0, len(clips), 32):
            batch = clips[start:start + 32]

            x, mask, y = collate_embeddings(batch)

            logits = model(x, mask)

            assert torch.isfinite(logits).all()

            probs = logits.softmax(dim=1)
            preds = logits.argmax(dim=1)

            for c, label, pred, p in zip(
                batch,
                y.tolist(),
                preds.tolist(),
                probs.tolist(),
                strict=True
            ):
                assert c["split"] == "val"
                assert label == labels[c["file_id"]]

                rows.append([
                    c["file_id"],
                    "val",
                    label,
                    pred,
                    *p
                ])

        df = pd.DataFrame(
            rows,
            columns=[
                "file_id",
                "split",
                "true_id",
                "pred_id",
                *[f"p_{n}" for n in names]
            ]
        )

        assert len(df) == 2782
        assert df.file_id.is_unique

        path = folder / "predictions_robust_val.csv"

        df.to_csv(path, index=False)

        print(
            f"Seed {seed} | "
            f"Epoch {best['epoch']} | "
            f"{len(df)} predictions | PASS"
        )

    print("ALL ROBUST PREDICTIONS COMPLETED")


if __name__ == "__main__":
    main()
