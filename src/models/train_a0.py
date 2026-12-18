import argparse
import csv
import hashlib
import json
import subprocess
import time
from pathlib import Path
import torch
from torch.utils.data import DataLoader

from src.models.audio_batch import collate_audio
from src.models.homesound_dataset import HomeSoundDataset, read_manifest, select_split
from src.models.attention_mlp import AttentionMLP
from src.models.mean_mlp import collate_embeddings
from src.models.yamnet_encoder import YAMNetEncoder
from src.models.yamnet_frontend import batch_to_patches

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "manifest" / "data_manifest.csv"
VERSION = "5class-v1"

def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()

def save_json(path, data):
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)

def save_tensor(path, data):
    temp = path.with_suffix(".pt.tmp")
    torch.save(data, temp)
    temp.replace(path)

def check_data(allow_pilot):
    records = read_manifest(MANIFEST)
    class_file = ROOT / "configs" / "class_map.json"
    classes = json.loads(class_file.read_text(encoding="utf-8-sig"))
    if sorted(classes.values()) != list(range(5)):
        raise ValueError("5 sinifli class_map lazımdır.")

    selected = {}
    missing, changed = [], []
    audio_hash = hashlib.sha256()
    print("Train və validation faylları yoxlanılır...", flush=True)
    for split in ("train", "val"):
        rows = select_split(records, split)
        selected[split] = []
        counts = dict.fromkeys(classes, 0)
        for row in rows:
            if classes.get(row["label"]) != int(row["label_id"]):
                raise ValueError(f"Sinif kodu uyğun gəlmir: {row['file_id']}")
            path = ROOT / row["path"]
            if not path.is_file():
                missing.append(row["file_id"])
                continue
            digest = sha256(path)
            if row.get("sha256") and digest != row["sha256"].strip().lower():
                changed.append(row["file_id"])
                continue
            audio_hash.update(f"{split}/{row['file_id']}/{digest}\n".encode())
            selected[split].append(row)
            counts[row["label"]] += 1
        print(f"{split}: {len(selected[split])}/{len(rows)} | {counts}", flush=True)

    mode = "pilot" if missing or changed else "full"
    print(f"Çatışmayan: {len(missing)} | SHA-256 fərqli: {len(changed)} | Rejim: {mode}")
    if mode == "pilot" and not allow_pilot:
        raise SystemExit("Tam təlim üçün WAV-ları tamamla. Sınaq üçün --allow-pilot əlavə et.")
    for key in ("file_id", "group_id", "sha256"):
        train = {r[key] for r in selected["train"] if r.get(key)}
        val = {r[key] for r in selected["val"] if r.get(key)}
        if train & val:
            raise ValueError(f"Train və val arasında ortaq {key} var.")
    for split, rows in selected.items():
        if {r["label"] for r in rows} != set(classes):
            raise ValueError(f"{split} bölgüsündə 5 sinfin hamısı üçün səs tapılmadı.")

    meta = {
        "version": VERSION,
        "mode": mode,
        "class_map": classes,
        "manifest_sha256": sha256(MANIFEST),
        "audio_sha256": audio_hash.hexdigest(),
        "weights_sha256": sha256(ROOT / "checkpoints" / "yamnet.h5"),
        "frontend_sha256": sha256(Path(__file__).with_name("yamnet_frontend.py")),
        "encoder_sha256": sha256(Path(__file__).with_name("yamnet_encoder.py")),
        "missing": missing,
        "hash_mismatch": changed,
        "counts": {s: len(rows) for s, rows in selected.items()}
    }
    return selected, meta

@torch.no_grad()
def get_embeddings(rows, path, device):
    if path.is_file():
        clips = torch.load(path, map_location="cpu", weights_only=True)
        if len(clips) != len(rows) or any(
            c["file_id"] != r["file_id"] or c["split"] != r["split"]
            or c["label_id"] != int(r["label_id"]) for c, r in zip(clips, rows)
        ):
            raise ValueError(f"Cache manifestə uyğun gəlmir: {path}")
        print(f"{path.stem}: {len(clips)} hazır embedding oxundu.", flush=True)
        return clips

    loader = DataLoader(
        HomeSoundDataset(rows, ROOT),
        batch_size=4,
        shuffle=False,
        collate_fn=collate_audio
    )
    encoder = YAMNetEncoder().to(device).eval()
    clips = []
    for waveforms, lengths, labels in loader:
        patches, counts = batch_to_patches(waveforms, lengths)
        vectors = torch.cat([encoder(p.to(device)).cpu() for p in patches.split(32)])
        if not torch.isfinite(vectors).all():
            raise ValueError("Embedding daxilində NaN və ya Inf var.")
        for emb, label in zip(vectors.split(counts), labels, strict=True):
            row = rows[len(clips)]
            clips.append({
                "file_id": row["file_id"],
                "split": row["split"],
                "label_id": int(label),
                "P": len(emb),
                "embeddings": emb.clone()
            })
        if len(clips) == 4 or len(clips) % 100 == 0 or len(clips) == len(rows):
            print(f"{path.stem} | YAMNet: {len(clips)}/{len(rows)}", flush=True)
    save_tensor(path, clips)
    return clips

def run_epoch(model, loader, weights, device, optimizer=None):
    training = optimizer is not None
    model.train(training)
    total_loss, total_weight = 0.0, 0.0
    matrix = torch.zeros(5, 5, dtype=torch.long)
    with torch.set_grad_enabled(training):
        for x, mask, labels in loader:
            x, mask, labels = x.to(device), mask.to(device), labels.to(device)
            if training:
                optimizer.zero_grad(set_to_none=True)
            logits = model(x, mask)
            loss = torch.nn.functional.cross_entropy(logits, labels, weight=weights)
            if not torch.isfinite(loss):
                raise ValueError("Loss sonlu deyil.")
            if training:
                loss.backward()
                optimizer.step()
            mass = weights[labels].sum().item()
            total_loss += loss.item() * mass
            total_weight += mass
            pairs = labels * 5 + logits.detach().argmax(dim=1)
            matrix += torch.bincount(pairs.cpu(), minlength=25).reshape(5, 5)

    tp = matrix.diag().double()
    precision = tp / matrix.sum(0).clamp_min(1)
    recall = tp / matrix.sum(1).clamp_min(1)
    f1 = 2 * tp / (matrix.sum(0) + matrix.sum(1)).clamp_min(1)
    return {
        "loss": total_loss / total_weight,
        "accuracy": (tp.sum() / matrix.sum()).item(),
        "macro_f1": f1.mean().item(),
        "f1": f1.tolist(),
        "precision": precision.tolist(),
        "recall": recall.tolist(),
        "confusion_matrix": matrix.tolist()
    }

def train(clips, config, device, folder, resume):
    torch.manual_seed(config["seed"])
    loaders = {
        s: DataLoader(
            data,
            batch_size=config["batch_size"],
            shuffle=(s == "train"),
            collate_fn=collate_embeddings
        ) for s, data in clips.items()
    }
    counts = torch.bincount(
        torch.tensor([c["label_id"] for c in clips["train"]]),
        minlength=5
    )
    weights = (counts.sum() / (5 * counts.float())).to(device)
    model = AttentionMLP().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config["lr"])
    best_f1, best_epoch, history = -1.0, 0, []

    if resume:
        state = torch.load(folder / "last.pt", map_location="cpu", weights_only=True)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        best_f1 = state["best_f1"]
        best_epoch = state["best_epoch"]
        history = state["history"]
        torch.set_rng_state(state["cpu_rng"])
        if device.type == "cuda":
            torch.cuda.set_rng_state(state["cuda_rng"])
        print(f"Son saxlanmış epoch: {len(history)}")

    print(f"A0 | {config['mode']} | seed {config['seed']} | {folder}", flush=True)
    for epoch in range(len(history) + 1, config["epochs"] + 1):
        if len(history) - best_epoch >= config["patience"]:
            break
        start = time.perf_counter()
        tr = run_epoch(model, loaders["train"], weights, device, optimizer)
        val = run_epoch(model, loaders["val"], weights, device)
        history.append({
            "epoch": epoch,
            "train": tr,
            "val": val,
            "seconds": time.perf_counter() - start
        })
        print(
            f"Epoch {epoch} | Train loss {tr['loss']:.4f} | "
            f"Val loss {val['loss']:.4f} | "
            f"Val macro-F1 {val['macro_f1']:.4f} | "
            f"Val accuracy {val['accuracy']:.2%}",
            flush=True
        )
        if val["macro_f1"] > best_f1:
            best_f1, best_epoch = val["macro_f1"], epoch
            save_tensor(folder / "best.pt", {
                "model": model.state_dict(),
                "epoch": epoch,
                "val": val,
                "config": config
            })
        save_tensor(folder / "last.pt", {
            "model": model.state_dict(),
            "optimizer": optimizer.state_dict(),
            "epoch": epoch,
            "best_f1": best_f1,
            "best_epoch": best_epoch,
            "history": history,
            "config": config,
            "cpu_rng": torch.get_rng_state(),
            "cuda_rng": torch.cuda.get_rng_state() if device.type == "cuda" else None
        })
        save_json(folder / "metrics.json", {
            "best_epoch": best_epoch,
            "best_macro_f1": best_f1,
            "epochs": history
        })
    print(f"Ən yaxşı epoch: {best_epoch} | Val macro-F1: {best_f1:.4f}")
    print("Model:", folder / "best.pt")

@torch.inference_mode()
def save_val_predictions(folder, clips, device):
    best = torch.load(folder / "best.pt", map_location="cpu", weights_only=True)
    config = best["config"]
    class_map = config["class_map"]
    names = sorted(class_map, key=class_map.get)
    if not clips or len(clips) != config["counts"]["val"]:
        raise ValueError("Validation səs sayı uyğun gəlmir.")
    if any(c["split"] != "val" for c in clips):
        raise ValueError("Yalnız validation səsləri qəbul edilir.")
    if len({c["file_id"] for c in clips}) != len(clips):
        raise ValueError("Təkrar file_id var.")

    model = AttentionMLP()
    model.load_state_dict(best["model"])
    model = model.to(device).eval()
    size = config["batch_size"]
    rows = []
    for start in range(0, len(clips), size):
        batch = clips[start:start + size]
        x, mask, labels = collate_embeddings(batch)
        logits = model(x.to(device), mask.to(device))
        if not torch.isfinite(logits).all():
            raise ValueError("Modelin çıxışında NaN və ya Inf var.")
        probs = logits.softmax(dim=1).cpu().tolist()
        preds = logits.argmax(dim=1).cpu().tolist()
        for clip, label, pred, p in zip(batch, labels.tolist(), preds, probs, strict=True):
            rows.append([clip["file_id"], "val", label, pred, *p])

    path = folder / "predictions_val.csv"
    temp = path.with_suffix(".csv.tmp")
    with temp.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["file_id", "split", "true_id", "pred_id"] + [f"p_{n}" for n in names])
        writer.writerows(rows)
    temp.replace(path)
    print(f"Validation | Epoch {best['epoch']} | {len(rows)} səs | {path}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-pilot", action="store_true")
    parser.add_argument("--seeds", type=int, nargs="+", default=[42])
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--require-gpu", action="store_true")
    args = parser.parse_args()
    if min(args.epochs, args.patience, args.batch_size, args.lr) <= 0:
        parser.error("Epoch, patience, batch ölçüsü və lr müsbət olmalıdır.")

    torch.set_num_threads(2)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if args.require_gpu and device.type != "cuda":
        parser.error("CUDA tapılmadı. GPU üçün Slurm job və PyTorch mühitini yoxla.")
    print("Hesablama qurğusu:", device, flush=True)
    rows, meta = check_data(args.allow_pilot)
    key = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()[:16]
    name = f"{meta['mode']}-{key}"
    cache = ROOT / "data" / "features" / "yamnet" / VERSION / name
    cache.mkdir(parents=True, exist_ok=True)
    save_json(cache / "metadata.json", meta)
    print("Embedding qovluğu:", cache, flush=True)
    clips = {
        s: get_embeddings(data, cache / f"{s}.pt", device)
        for s, data in rows.items()
    }

    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None

    for seed in args.seeds:
        config = {
            "seed": seed,
            "mode": meta["mode"],
            "class_map": meta["class_map"],
            "counts": meta["counts"],
            "cache": name,
            "version": VERSION,
            "commit": commit,
            "torch": str(torch.__version__),
            "device": str(device),
            "optimizer": "Adam",
            "model": "AttentionMLP",
            "loss": "train-weighted CE",
            "lr": args.lr,
            "batch_size": args.batch_size,
            "epochs": args.epochs,
            "patience": args.patience,
            "trainer_sha256": sha256(Path(__file__)),
            "mlp_sha256": sha256(Path(__file__).with_name("attention_mlp.py"))
        }
        settings = {
            k: v for k, v in config.items()
            if k not in ("commit", "epochs")
        }
        run_key = hashlib.sha256(
            json.dumps(settings, sort_keys=True).encode()
        ).hexdigest()[:10]
        folder = ROOT / "runs" / "a0" / name / f"seed-{seed}-{run_key}"
        folder.mkdir(parents=True, exist_ok=True)
        resume = args.resume and (folder / "last.pt").is_file()
        if (folder / "last.pt").is_file() and not resume:
            raise SystemExit("Nəticə artıq var. Davam üçün --resume əlavə et.")
        save_json(folder / "config.json", config)
        train(clips, config, device, folder, resume)
        save_val_predictions(folder, clips["val"], device)

if __name__ == "__main__":
    main()