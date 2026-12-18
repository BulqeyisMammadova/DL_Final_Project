
import argparse
import random
import json
import csv
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

from torch.utils.data import DataLoader
from sklearn.metrics import f1_score, accuracy_score

from src.models.cnn_clip import HomeSoundClipCNN
from src.models.homesound_dataset import HomeSoundDataset
from src.models.audio_batch import collate_audio

import time
import hashlib


ROOT = Path(__file__).resolve().parents[2]

NUM_CLASSES = 5

CLASS_NAMES = [
    "other",
    "door_knock",
    "doorbell",
    "alarm",
    "baby_cry"
]


def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def create_dataloaders(batch_size, seed):

    manifest = pd.read_csv(
        ROOT / "manifest/data_manifest.csv"
    )

    train_df = manifest[
        manifest["split"] == "train"
    ].copy()

    val_df = manifest[
        manifest["split"] == "val"
    ].copy()

    train_dataset = HomeSoundDataset(
        train_df.to_dict("records"),
        ROOT
    )

    val_dataset = HomeSoundDataset(
        val_df.to_dict("records"),
        ROOT
    )

    generator = torch.Generator()
    generator.manual_seed(seed)

    train_loader = DataLoader(
        train_dataset,
        batch_size=batch_size,
        shuffle=True,
        collate_fn=collate_audio,
        num_workers=0,
        generator=generator
    )

    val_loader = DataLoader(
        val_dataset,
        batch_size=batch_size,
        shuffle=False,
        collate_fn=collate_audio,
        num_workers=0
    )

    counts = (
        train_df["label_id"]
        .value_counts()
        .reindex(range(NUM_CLASSES), fill_value=0)
        .sort_index()
    )

    if (counts == 0).any():
        raise ValueError(
            "A class is missing from the training split."
        )

    weights = len(train_df) / (
        NUM_CLASSES * counts.to_numpy()
    )

    class_weights = torch.tensor(
        weights,
        dtype=torch.float32
    )

    return train_loader, val_loader, class_weights


def train_one_epoch(
    model,
    loader,
    criterion,
    optimizer,
    device,
    max_batches=None
):
    model.train()

    total_loss = 0.0
    total_weight = 0.0

    all_labels = []
    all_predictions = []

    for batch_idx, (waveforms, lengths, labels) in enumerate(loader):

        if max_batches is not None and batch_idx >= max_batches:
            break

        waveforms = waveforms.to(device)
        labels = labels.to(device)

        optimizer.zero_grad()

        outputs = model(waveforms, lengths)

        loss = criterion(outputs, labels)

        if not torch.isfinite(loss):
            raise RuntimeError("Non-finite training loss detected.")

        loss.backward()

        optimizer.step()

        predictions = outputs.argmax(dim=1)

        if criterion.weight is not None:
            batch_weight = criterion.weight[labels].sum().item()
        else:
            batch_weight = labels.size(0)

        total_loss += loss.item() * batch_weight
        total_weight += batch_weight

        all_labels.extend(labels.detach().cpu().tolist())
        all_predictions.extend(
            predictions.detach().cpu().tolist()
        )

        if (batch_idx + 1) % 20 == 0:
            print(
                f"Batch {batch_idx + 1}/{len(loader)} "
                f"| Loss: {loss.item():.4f}"
            )

    if total_weight == 0:
        raise RuntimeError("No training samples processed.")

    epoch_loss = total_loss / total_weight

    epoch_accuracy = accuracy_score(
        all_labels,
        all_predictions
    )

    epoch_f1 = f1_score(
        all_labels,
        all_predictions,
        labels=list(range(NUM_CLASSES)),
        average="macro",
        zero_division=0
    )

    return {
        "loss": epoch_loss,
        "accuracy": epoch_accuracy,
        "macro_f1": epoch_f1
    }


def validate_one_epoch(
    model,
    loader,
    criterion,
    device,
    max_batches=None
):
    model.eval()

    total_loss = 0.0
    total_weight = 0.0

    all_labels = []
    all_predictions = []

    with torch.no_grad():

        for batch_idx, (waveforms, lengths, labels) in enumerate(loader):

            if max_batches is not None and batch_idx >= max_batches:
                break

            waveforms = waveforms.to(device)
            labels = labels.to(device)

            outputs = model(waveforms, lengths)

            loss = criterion(outputs, labels)

            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite validation loss detected.")

            predictions = outputs.argmax(dim=1)

            if criterion.weight is not None:
                batch_weight = criterion.weight[labels].sum().item()
            else:
                batch_weight = labels.size(0)

            total_loss += loss.item() * batch_weight
            total_weight += batch_weight

            all_labels.extend(labels.cpu().tolist())
            all_predictions.extend(
                predictions.cpu().tolist()
            )

    if total_weight == 0:
        raise RuntimeError("No validation samples processed.")

    epoch_loss = total_loss / total_weight

    epoch_accuracy = accuracy_score(
        all_labels,
        all_predictions
    )

    epoch_f1 = f1_score(
        all_labels,
        all_predictions,
        labels=list(range(NUM_CLASSES)),
        average="macro",
        zero_division=0
    )

    return {
        "loss": epoch_loss,
        "accuracy": epoch_accuracy,
        "macro_f1": epoch_f1
    }


def save_checkpoint(
    path,
    model,
    optimizer,
    epoch,
    best_f1,
    best_epoch,
    patience_counter,
    config,
    train_loader
):
    checkpoint = {
        "epoch": epoch,
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "best_f1": best_f1,
        "best_epoch": best_epoch,
        "patience_counter": patience_counter,
        "config": config,
        "torch_rng_state": torch.get_rng_state(),
        "python_rng_state": random.getstate(),
        "numpy_rng_state": np.random.get_state(),
        "loader_rng_state": train_loader.generator.get_state(),
        "cuda_rng_state": (
            torch.cuda.get_rng_state_all()
            if torch.cuda.is_available()
            else None
        )
    }

    path = Path(path)
    temp_path = path.with_suffix(".tmp")

    torch.save(checkpoint, temp_path)
    temp_path.replace(path)


def load_checkpoint(
    path,
    model,
    optimizer,
    device,
    train_loader
):
    checkpoint = torch.load(
        path,
        map_location="cpu",
        weights_only=False
    )

    model.load_state_dict(
        checkpoint["model_state_dict"]
    )

    optimizer.load_state_dict(
        checkpoint["optimizer_state_dict"]
    )

    torch.set_rng_state(
        checkpoint["torch_rng_state"]
    )

    random.setstate(
        checkpoint["python_rng_state"]
    )

    np.random.set_state(
        checkpoint["numpy_rng_state"]
    )

    train_loader.generator.set_state(
        checkpoint["loader_rng_state"]
    )

    if (
        device.type == "cuda"
        and checkpoint["cuda_rng_state"] is not None
    ):
        torch.cuda.set_rng_state_all(
            checkpoint["cuda_rng_state"]
        )

    return checkpoint


def save_json(path, data):

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


def append_metrics(path, metrics):

    file_exists = path.exists()

    with open(
        path,
        "a",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(metrics.keys())
        )

        if not file_exists:
            writer.writeheader()

        writer.writerow(metrics)


def run_training(args):

    set_seed(args.seed)

    torch.set_num_threads(args.threads)

    if args.device == "auto":
        device = torch.device(
            "cuda" if torch.cuda.is_available()
            else "cpu"
        )
    else:
        device = torch.device(args.device)

    train_loader, val_loader, weights = (
        create_dataloaders(
            batch_size=args.batch_size,
            seed=args.seed
        )
    )

    model = HomeSoundClipCNN(
        num_classes=NUM_CLASSES
    ).to(device)

    if args.sqrt_weighted:
        weights = weights.sqrt()

    use_weights = args.weighted or args.sqrt_weighted

    criterion = nn.CrossEntropyLoss(
        weight=weights.to(device)
        if use_weights
        else None
    )

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=args.lr
    )

    run_dir = ROOT / "runs" / "cnn" / args.run_name

    manifest_path = ROOT / "manifest/data_manifest.csv"

    manifest_hash = hashlib.sha256(
        manifest_path.read_bytes()
    ).hexdigest()

    config = {
        "model_id": "C0",
        "run_id": args.run_name,
        "seed": args.seed,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.lr,
        "optimizer": "Adam",
        "weighted_loss": use_weights,
        "class_weights": (
            weights.tolist()
            if use_weights else None
        ),
        "patience": args.patience,
        "device": str(device),
        "num_classes": NUM_CLASSES,
        "class_names": CLASS_NAMES,
        "train_samples": len(train_loader.dataset),
        "val_samples": len(val_loader.dataset),
        "manifest_sha256": manifest_hash,
        "torch_version": str(torch.__version__),
        "aggregation": "mean_logits",
        "max_train_batches": args.max_train_batches,
        "max_val_batches": args.max_val_batches,
        "smoke_test": (
            args.max_train_batches is not None
            or args.max_val_batches is not None
        )
    }

    start_epoch = 1
    best_f1 = -1.0
    best_epoch = 0
    patience_counter = 0

    if args.resume:

        checkpoint = load_checkpoint(
            args.resume,
            model,
            optimizer,
            device,
            train_loader
        )

        old_config = checkpoint["config"]

        for key, value in config.items():
            if key != "epochs" and old_config.get(key) != value:
                raise ValueError(
                    f"Resume config mismatch: {key}"
                )

        if Path(args.resume).resolve() != (
            run_dir / "last.pt"
        ).resolve():
            raise ValueError(
                "Resume must use last.pt from the same run."
            )

        start_epoch = checkpoint["epoch"] + 1
        best_f1 = checkpoint["best_f1"]
        best_epoch = checkpoint["best_epoch"]
        patience_counter = checkpoint["patience_counter"]

        if start_epoch > args.epochs:
            raise ValueError(
                "Increase --epochs to continue training."
            )

        if patience_counter >= args.patience:
            raise ValueError(
                "This run has already reached early stopping."
            )

        print(f"Resuming from epoch {start_epoch}")

    else:

        run_dir.mkdir(
            parents=True,
            exist_ok=False
        )

    save_json(run_dir / "config.json", config)

    print("\nDevice:", device)
    print("Run directory:", run_dir)
    print("Weighted loss:", use_weights)
    print("Square-root weights:", args.sqrt_weighted)
    print("Class weights:",
          weights.tolist() if use_weights else None)
    print("Seed:", args.seed)

    for epoch in range(start_epoch, args.epochs + 1):

        epoch_start = time.perf_counter()

        print(f"\nEpoch {epoch}/{args.epochs}")

        train_metrics = train_one_epoch(
            model,
            train_loader,
            criterion,
            optimizer,
            device,
            max_batches=args.max_train_batches
        )

        val_metrics = validate_one_epoch(
            model,
            val_loader,
            criterion,
            device,
            max_batches=args.max_val_batches
        )

        epoch_time = time.perf_counter() - epoch_start

        current_f1 = val_metrics["macro_f1"]

        improved = current_f1 > best_f1

        if improved:

            best_f1 = current_f1
            best_epoch = epoch
            patience_counter = 0

        else:

            patience_counter += 1

        metrics = {
            "epoch": epoch,
            "train_loss": train_metrics["loss"],
            "train_accuracy": train_metrics["accuracy"],
            "train_macro_f1": train_metrics["macro_f1"],
            "val_loss": val_metrics["loss"],
            "val_accuracy": val_metrics["accuracy"],
            "val_macro_f1": current_f1,
            "best_val_macro_f1": best_f1,
            "patience_counter": patience_counter,
            "epoch_time_s": epoch_time
        }

        append_metrics(
            run_dir / "history.csv",
            metrics
        )

        print(
            f"Train Loss: {train_metrics['loss']:.4f} | "
            f"Train F1: {train_metrics['macro_f1']:.4f}"
        )

        print(
            f"Val Loss: {val_metrics['loss']:.4f} | "
            f"Val F1: {current_f1:.4f}"
        )

        if improved:

            save_checkpoint(
                run_dir / "best.pt",
                model,
                optimizer,
                epoch,
                best_f1,
                best_epoch,
                patience_counter,
                config,
                train_loader
            )

            print("New best checkpoint saved.")

        save_checkpoint(
            run_dir / "last.pt",
            model,
            optimizer,
            epoch,
            best_f1,
            best_epoch,
            patience_counter,
            config,
            train_loader
        )

        print(
            f"Patience: {patience_counter}/{args.patience}"
        )

        if patience_counter >= args.patience:

            print("Early stopping triggered.")
            break

    summary = {
        "model_id": "C0",
        "run_id": args.run_name,
        "best_epoch": best_epoch,
        "best_val_macro_f1": best_f1,
        "last_epoch": epoch,
        "early_stopped": (
            patience_counter >= args.patience
        ),
        "smoke_test": config["smoke_test"]
    }

    save_json(
        run_dir / "summary.json",
        summary
    )

    print("\nTraining completed.")
    print("Best epoch:", best_epoch)
    print(f"Best validation Macro-F1: {best_f1:.4f}")
    print("Results saved to:", run_dir)



def parse_args():

    parser = argparse.ArgumentParser(
        description="Train HomeSound C0 CNN"
    )

    parser.add_argument(
        "--epochs", type=int, default=50
    )

    parser.add_argument(
        "--batch-size", type=int, default=16
    )

    parser.add_argument(
        "--lr", type=float, default=0.001
    )

    parser.add_argument(
        "--patience", type=int, default=7
    )

    parser.add_argument(
        "--seed", type=int, default=42
    )

    parser.add_argument(
        "--threads", type=int, default=2
    )

    weight_group = parser.add_mutually_exclusive_group()

    weight_group.add_argument(
        "--weighted", action="store_true"
    )

    weight_group.add_argument(
        "--sqrt-weighted", action="store_true"
    )

    parser.add_argument(
        "--device",
        choices=["auto", "cpu", "cuda"],
        default="auto"
    )

    parser.add_argument(
        "--run-name",
        type=str,
        required=True
    )

    parser.add_argument(
        "--resume",
        type=str,
        default=None
    )

    parser.add_argument(
        "--max-train-batches",
        type=int,
        default=None
    )

    parser.add_argument(
        "--max-val-batches",
        type=int,
        default=None
    )

    args = parser.parse_args()

    for name in [
        "epochs", "batch_size", "patience", "threads",
        "max_train_batches", "max_val_batches"
    ]:
        value = getattr(args, name)

        if value is not None and value <= 0:
            parser.error(f"{name} must be positive")

    if args.lr <= 0:
        parser.error("Learning rate must be positive")

    return args


if __name__ == "__main__":

    args = parse_args()

    run_training(args)
