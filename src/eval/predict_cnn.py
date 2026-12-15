import argparse
import csv
import json
from pathlib import Path

import torch
from torch.utils.data import DataLoader
from tqdm import tqdm

from src.models.cnn_clip import HomeSoundClipCNN
from src.models.homesound_dataset import (
    HomeSoundDataset,
    read_manifest,
    select_split,
)
from src.models.audio_batch import collate_audio


ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--manifest", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--split", default="val")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument(
        "--device",
        choices=["auto", "cpu", "cuda"],
        default="auto",
    )
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--limit", type=int, default=None)

    args = parser.parse_args()

    torch.set_num_threads(args.threads)

    if args.device == "auto":
        device = torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )
    else:
        device = torch.device(args.device)

    print("Device:", device)

    with open(ROOT / "configs/class_map.json") as f:
        class_map = json.load(f)

    class_names = [
        name for name, idx in sorted(
            class_map.items(),
            key=lambda item: item[1],
        )
    ]

    records = read_manifest(ROOT / args.manifest)
    records = select_split(records, args.split)

    if args.limit is not None:
        if args.limit <= 0:
            raise ValueError("Limit must be positive.")
        records = records[:args.limit]

    if not records:
        raise ValueError("No records found.")

    file_ids = [r["file_id"] for r in records]

    if len(file_ids) != len(set(file_ids)):
        raise ValueError("Duplicate file IDs in manifest.")

    dataset = HomeSoundDataset(records, ROOT)

    loader = DataLoader(
        dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=0,
        collate_fn=collate_audio,
    )

    checkpoint = torch.load(
        ROOT / args.checkpoint,
        map_location="cpu",
        weights_only=False,
    )

    model = HomeSoundClipCNN(
        num_classes=len(class_names)
    )

    model.load_state_dict(
        checkpoint["model_state_dict"],
        strict=True,
    )

    model.to(device)
    model.eval()

    print("Checkpoint:", args.checkpoint)
    print("Checkpoint epoch:", checkpoint.get("epoch"))
    print("Classes:", class_names)
    print("Samples:", len(dataset))

    predictions = []
    offset = 0

    with torch.inference_mode():
        for waveforms, lengths, labels in tqdm(
            loader,
            desc="CNN inference",
        ):
            waveforms = waveforms.to(device)

            logits = model(waveforms, lengths)

            probabilities = torch.softmax(
                logits, dim=1
            ).cpu()

            if not torch.isfinite(probabilities).all():
                raise RuntimeError(
                    "Non-finite probabilities detected."
                )

            predicted_ids = probabilities.argmax(dim=1)

            for i in range(len(labels)):
                record = records[offset + i]

                true_id = int(labels[i])

                if true_id != int(record["label_id"]):
                    raise RuntimeError("Label mismatch.")

                row = {
                    "file_id": record["file_id"],
                    "split": record["split"],
                    "true_id": true_id,
                    "pred_id": int(predicted_ids[i]),
                }

                for class_id, name in enumerate(class_names):
                    row[f"p_{name}"] = float(
                        probabilities[i, class_id]
                    )

                predictions.append(row)

            offset += len(labels)

    if len(predictions) != len(records):
        raise RuntimeError("Prediction count mismatch.")

    output_path = ROOT / args.out
    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    columns = [
        "file_id",
        "split",
        "true_id",
        "pred_id",
    ] + [
        f"p_{name}" for name in class_names
    ]

    with output_path.open(
        "x",
        newline="",
        encoding="utf-8",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=columns,
        )
        writer.writeheader()
        writer.writerows(predictions)

    print("Predictions:", len(predictions))
    print("Saved to:", output_path)


if __name__ == "__main__":
    main()
