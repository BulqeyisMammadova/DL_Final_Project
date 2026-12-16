"""HomeSound W3. Run without flags for CPU checks, --submit for one Slurm job, --status for results."""
import argparse
import csv
import hashlib
import json
import os
import statistics
import subprocess
import zipfile
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

TEAM = Path("/data/teams/team13")
ROOT = TEAM / "homesound_w3_296c877"
KEY = "full-37be1043a54b6109"
VERSION = "5class-v1"
CACHE = ROOT / "data/features/yamnet" / VERSION / KEY
BASE = ROOT / "runs/d0" / KEY
WORK = TEAM / "W3_D1_171"
OUT = WORK / "runs/d1" / KEY
COUNTS = {"train": 3842, "val": 687}
NAMES = ["other", "door_knock", "doorbell", "alarm", "baby_cry"]
SEEDS = [42, 17, 2026]
HP = dict(lr=0.001, batch_size=32, epochs=30, patience=5, optimizer="Adam",
          loss="train-weighted CE", model="MeanMaxMLP", dropout=0.3, dims=[2048, 256, 5])

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def save(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    if path.suffix == ".pt":
        torch.save(value, temp)
    else:
        temp.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temp.replace(path)

def load(path):
    return torch.load(path, map_location="cpu", weights_only=True)

def pool_clip(x):
    # Each stored clip contains only its real patches. No batch padding is included.
    return torch.cat((x.mean(dim=0), x.amax(dim=0)))

class MeanMaxMLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(2048, 256),
            nn.ReLU(),
            nn.Dropout(HP["dropout"]),
            nn.Linear(256, 5)
        )

    def forward(self, features):
        return self.mlp(features)

def prepare():
    meta = json.loads((CACHE / "metadata.json").read_text(encoding="utf-8"))
    key = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()[:16]
    classes = {name: i for i, name in enumerate(NAMES)}
    require(meta["mode"] == "full" and KEY == "full-" + key, "D0 cache identifikatoru fərqlidir.")
    require(not meta.get("missing") and not meta.get("hash_mismatch"), "D0 cache natamamdır.")
    require(meta["counts"] == COUNTS and meta["version"] == VERSION, "Cache sayı və ya versiyası fərqlidir.")
    require(meta["class_map"] == classes, "Cache sinifləri uyğun gəlmir.")
    require(json.loads((ROOT / "configs/class_map.json").read_text()) == classes, "Sinif xəritəsi dəyişib.")
    manifest = ROOT / "manifest/data_manifest.csv"
    require(digest(manifest) == meta["manifest_sha256"], "D0 manifesti dəyişib.")
    records = read_rows(manifest)
    rows = {s: [r for r in records if r["split"] == s] for s in COUNTS}
    for field in ["file_id", "group_id", "sha256"]:
        a, b = [{r[field] for r in rows[s] if r.get(field)} for s in ("train", "val")]
        require(a.isdisjoint(b), f"Train və val arasında ortaq {field} var.")
    data, hashes = {}, {}
    for split, count in COUNTS.items():
        path = CACHE / (split + ".pt")
        hashes[split] = digest(path)
        clips = load(path)
        require(len(clips) == len(rows[split]) == count, f"{split} sayı fərqlidir.")
        require(len({r["file_id"] for r in rows[split]}) == count, "Təkrar file_id var.")
        features = torch.empty(count, 2048)
        labels = torch.empty(count, dtype=torch.long)
        for i, (clip, row) in enumerate(zip(clips, rows[split], strict=True)):
            fid = row["file_id"]
            require(clip["file_id"] == fid and clip["split"] == split, f"Cache sırası səhvdir {fid}")
            require(clip["label_id"] == int(row["label_id"]) == classes[row["label"]], f"Sinif fərqlidir {fid}")
            x = clip["embeddings"]
            require(x.shape == (clip["P"], 1024) and len(x) > 0 and x.dtype == torch.float32,
                    f"Embedding ölçüsü və ya tipi səhvdir {fid}")
            features[i] = pool_clip(x)
            labels[i] = clip["label_id"]
        del clips, clip, x
        require(torch.isfinite(features).all().item(), "NaN və ya Inf tapıldı.")
        require(set(labels.tolist()) == set(range(5)), f"{split} üçün 5 sinif lazımdır.")
        data[split] = TensorDataset(features, labels)
        print(f"{split} {list(features.shape)}   siniflər {labels.bincount().tolist()}", flush=True)
    ids = [r["file_id"] for r in rows["val"]]
    return data, ids, hashes

def check_model(data):
    # No weights are updated during this CPU check.
    torch.manual_seed(42)
    x, y = data["train"].tensors
    idx = torch.stack([torch.where(y == k)[0][0] for k in range(5)])
    model = MeanMaxMLP().eval()
    logits = model(x[idx])
    require(logits.shape == (5, 5), "Model çıxışı uyğun gəlmir.")
    loss = nn.functional.cross_entropy(logits, y[idx])
    loss.backward()
    require(torch.isfinite(loss).item() and all(p.grad is not None and torch.isfinite(p.grad).all().item()
            for p in model.parameters()), "Gradient və ya loss sonlu deyil.")
    print("2048 → 256 → 5 · CPU yoxlaması keçdi.")

def scores(y, pred):
    cm = torch.bincount(5 * y.cpu() + pred.cpu(), minlength=25).reshape(5, 5)
    tp = cm.diag().double()
    p = tp / cm.sum(0).clamp_min(1)
    r = tp / cm.sum(1).clamp_min(1)
    f = 2 * tp / (cm.sum(1) + cm.sum(0)).clamp_min(1)
    return dict(macro_f1=f.mean().item(), accuracy=(tp.sum()/cm.sum()).item(),
                precision=p.tolist(), recall=r.tolist(), f1=f.tolist(), confusion_matrix=cm.tolist())

def run_epoch(model, loader, weights, device, optimizer=None):
    training = optimizer is not None
    model.train(training)
    all_y, out = [], []
    total = mass = 0.0
    with torch.set_grad_enabled(training):
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            if training:
                optimizer.zero_grad(set_to_none=True)
            logits = model(x)
            loss = nn.functional.cross_entropy(logits, y, weight=weights)
            require(torch.isfinite(loss).item(), "Loss sonlu deyil.")
            if training:
                loss.backward()
                optimizer.step()
            w = weights[y].sum().item()
            total += w * loss.item()
            mass += w
            all_y.append(y.cpu())
            out.append(logits.detach().cpu())
    metrics = scores(torch.cat(all_y), torch.cat(out).argmax(1))
    metrics["loss"] = total / mass
    return metrics

def predictions(path, ids, labels, probs):
    require(probs.shape == (len(ids), 5) and len(ids) == len(labels), "Proqnoz sayı səhvdir.")
    require(torch.isfinite(probs).all().item() and (probs >= 0).all().item() and
            (probs.sum(1) - 1).abs().max().item() < 1e-5, "Ehtimallar yanlışdır.")
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["file_id", "split", "true_id", "pred_id"] + ["p_" + n for n in NAMES])
        for fid, y, pred, row in zip(ids, labels.tolist(), probs.argmax(1).tolist(), probs.tolist(), strict=True):
            writer.writerow([fid, "val", y, pred, *row])
    tmp.replace(path)

def train_seed(data, ids, hashes, seed, device):
    torch.manual_seed(seed)
    folder = OUT / f"seed-{seed}"
    folder.mkdir(parents=True, exist_ok=True)
    config = dict(HP, seed=seed, counts=COUNTS, cache=KEY, version=VERSION, class_names=NAMES,
                  cache_sha256=hashes, script_sha256=digest(Path(__file__)),
                  torch=str(torch.__version__), device=str(device))
    conf = folder / "config.json"
    if conf.exists():
        require(config == json.loads(conf.read_text(encoding="utf-8")), "D1 parametrləri dəyişib.")
    save(conf, config)
    loaders = {s: DataLoader(ds, batch_size=HP["batch_size"], shuffle=(s == "train")) for s, ds in data.items()}
    counts = data["train"].tensors[1].bincount(minlength=5)
    weights = (counts.sum() / (5 * counts.float())).to(device)
    model = MeanMaxMLP().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=HP["lr"])
    last, best = folder / "last.pt", folder / "best.pt"
    history, best_f1, best_epoch = [], -1.0, 0
    if last.is_file():
        state = load(last)
        require(state["config"] == config, "Checkpoint D1 ilə uyğun gəlmir.")
        model.load_state_dict(state["model"])
        opt.load_state_dict(state["optimizer"])
        history, best_f1, best_epoch = state["history"], state["best_f1"], state["best_epoch"]
        torch.set_rng_state(state["cpu_rng"])
        if device.type == "cuda":
            torch.cuda.set_rng_state(state["cuda_rng"])
    for epoch in range(len(history) + 1, HP["epochs"] + 1):
        if len(history) - best_epoch >= HP["patience"]:
            break
        train = run_epoch(model, loaders["train"], weights, device, opt)
        val = run_epoch(model, loaders["val"], weights, device)
        history.append(dict(epoch=epoch, train=train, val=val))
        print(f"D1 | seed {seed} | epoch {epoch} | train loss {train['loss']:.4f} | val F1 {val['macro_f1']:.4f}", flush=True)
        if val["macro_f1"] > best_f1:
            best_f1, best_epoch = val["macro_f1"], epoch
            save(best, dict(model=model.state_dict(), epoch=epoch, val=val, config=config))
        save(last, dict(model=model.state_dict(), optimizer=opt.state_dict(), history=history,
                        best_f1=best_f1, best_epoch=best_epoch, config=config, cpu_rng=torch.get_rng_state(),
                        cuda_rng=torch.cuda.get_rng_state() if device.type == "cuda" else None))
    save(folder / "metrics.json", dict(best_epoch=best_epoch, best_macro_f1=best_f1, epochs=history))
    checkpoint = load(best)
    require(checkpoint["config"] == config and checkpoint["epoch"] == best_epoch, "Ən yaxşı checkpoint fərqlidir.")
    model.load_state_dict(checkpoint["model"])
    model.eval()
    with torch.no_grad():
        probs = torch.cat([model(x.to(device)).softmax(1).cpu() for x, _ in loaders["val"]])
    y = data["val"].tensors[1]
    require(scores(y, probs.argmax(1))["confusion_matrix"] == checkpoint["val"]["confusion_matrix"],
            "Saxlanmış modelin validation proqnozları fərqlidir.")
    predictions(folder / "predictions_val.csv", ids, y, probs)
    print(f"Seed {seed} | ən yaxşı epoch {best_epoch} | val Macro-F1 {best_f1:.2%}", flush=True)
    return probs.double()

def baseline(ids, labels):
    result = {}
    for seed in SEEDS:
        paths = list(BASE.glob(f"seed-{seed}-*/predictions_val.csv"))
        if len(paths) != 1:
            print(f"D0 seed {seed} üçün unikal proqnoz faylı tapılmadı. Yalnız D1 göstərilir.")
            return {}
        rows = read_rows(paths[0])
        lookup = {r["file_id"]: r for r in rows}
        require(len(rows) == len(ids) and set(lookup) == set(ids), "D0 ilə D1 validation ID-ləri fərqlidir.")
        values = []
        for fid, y in zip(ids, labels.tolist(), strict=True):
            r = lookup[fid]
            require(r["split"] == "val" and int(r["true_id"]) == y, f"D0 etiketi fərqlidir {fid}")
            p = [float(r["p_" + n]) for n in NAMES]
            require(min(p) >= 0 and abs(sum(p)-1) < 1e-5 and p.index(max(p)) == int(r["pred_id"]),
                    f"D0 proqnozu səhvdir {fid}")
            values.append(p)
        result[seed] = torch.tensor(values, dtype=torch.float64)
    return result

def report(name, probs, labels):
    by_seed = {str(k): scores(labels, p.argmax(1)) for k, p in probs.items()}
    f1 = [m["macro_f1"] for m in by_seed.values()]
    avg = torch.stack(list(probs.values())).mean(0)
    ensemble = scores(labels, avg.argmax(1))
    print(f"{name} | seed ortası {statistics.mean(f1):.2%} | SD {statistics.stdev(f1):.4f} | ensemble {ensemble['macro_f1']:.2%}")
    return dict(by_seed=by_seed, mean_macro_f1=statistics.mean(f1), sd_macro_f1=statistics.stdev(f1),
                mean_accuracy=statistics.mean(m["accuracy"] for m in by_seed.values()), ensemble=ensemble), avg

def experiment(data, ids, hashes, device):
    y = data["val"].tensors[1]
    d0 = baseline(ids, y)
    d1 = {seed: train_seed(data, ids, hashes, seed, device) for seed in SEEDS}
    print("Validation · eyni kliplər · əlavə hədd olmadan")
    result = dict(class_names=NAMES, count=len(ids), split="val", seeds=SEEDS, pooling="mean+max",
                  source_cache=KEY, slurm_job_id=os.getenv("SLURM_JOB_ID"))
    if d0:
        result["D0"], _ = report("D0", d0, y)
    result["D1"], avg = report("D1", d1, y)
    predictions(OUT / "predictions_val_ensemble.csv", ids, y, avg)
    if d0:
        delta = 100 * (result["D1"]["mean_macro_f1"] - result["D0"]["mean_macro_f1"])
        result["delta_macro_f1_pp"] = delta
        print(f"D1 − D0 | orta Macro-F1 fərqi {delta:+.2f} faiz bəndi")
    save(OUT / "summary.json", result)
    paths = [WORK / "train_d1.py", WORK / "train_d1.sh", OUT / "summary.json", OUT / "predictions_val_ensemble.csv"]
    for seed in SEEDS:
        paths.extend(OUT / f"seed-{seed}" / n for n in ["config.json", "metrics.json", "predictions_val.csv"])
    temp = WORK / "D1_val.zip.tmp"
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for path in paths:
            package.write(path, str(path.relative_to(WORK)))
    temp.replace(WORK / "D1_val.zip")
    print("D1 BİTDİ", WORK / "D1_val.zip", flush=True)

BATCH = """#!/bin/bash
#SBATCH --job-name=W3_D1
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=00:30:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=W3_D1-%j.out
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
exec /data/teams/team13/venv/bin/python -B -u train_d1.py --worker
"""

def command(*args):
    p = subprocess.run(args, cwd=WORK, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip()[-1200:])
    return p.stdout.strip()

def submit():
    import fcntl
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "submit.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if (WORK / "D1_val.zip").is_file():
            print("D1 artıq bitib. Nəticələr", WORK / "D1_val.zip")
            return
        active = command("squeue", "--me", "--noheader", "--format=%i|%j|%T")
        if any("|W3_D1|" in line for line in active.splitlines()):
            print("D1 artıq növbədədir. İkinci iş göndərilmədi.")
            return
        rec = WORK / "job.txt"
        if rec.exists():
            jid = rec.read_text().strip()
            require(jid.isdigit(), "Slurm nömrəsini yoxla.")
            state = command("sacct", "-X", "-n", "-j", jid, "--format=State%32", "-P").split()
            if not state or state[0].split("+")[0] not in {"FAILED","CANCELLED","TIMEOUT","OUT_OF_MEMORY","NODE_FAIL","PREEMPTED"}:
                print("Əvvəlki D1 işi", jid, "· Yeni iş göndərilmədi.")
                return
        for filename, value in [("train_d1.py", Path(__file__).read_bytes()), ("train_d1.sh", BATCH.encode())]:
            dest = WORK / filename
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(value)
            require(dest.read_bytes() == value, f"{filename} dəyişib. Əvvəlki fayl qorundu.")
        command("bash", "-n", "train_d1.sh")
        jid = command("sbatch", "--parsable", "train_d1.sh").split(";")[0]
        require(jid.isdigit(), "Slurm iş nömrəsini squeue --me ilə yoxla.")
        rec.write_text(jid + "\n")
        print("W3_D1 · Job ID", jid, "· 1 GPU · maksimum 30 dəqiqə")

def status():
    path = WORK / "job.txt"
    if not path.exists():
        print("D1 üçün hələ iş nömrəsi yoxdur.")
        return
    jid = path.read_text().strip()
    require(jid.isdigit(), "İş nömrəsi yanlışdır.")
    print("W3_D1 · Job ID", jid)
    state = command("squeue", "--me", "--noheader", "--format=%i|%j|%T|%M|%R")
    print(next((line for line in state.splitlines() if line.startswith(jid + "|")), "Aktiv növbədə görünmür."))
    log = WORK / f"W3_D1-{jid}.out"
    if log.exists():
        print("\n".join(log.read_text(errors="replace").splitlines()[-12:]))
    if (WORK / "D1_val.zip").is_file():
        print("Arxiv", WORK / "D1_val.zip")

def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Yalnız CPU yoxlaması")
    mode.add_argument("--submit", action="store_true", help="D1-i Slurm növbəsinə göndər")
    mode.add_argument("--status", action="store_true", help="İşin statusunu oxu")
    mode.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    torch.set_num_threads(2)
    if args.status:
        status()
        return
    if args.worker:
        require(os.getenv("SLURM_JOB_NAME") == "W3_D1", "Bu əmri D1 Slurm işi icra edir.")
        require(os.getenv("SLURM_JOB_ID") and torch.cuda.is_available(), "D1 üçün Slurm və CUDA lazımdır.")
        print("D1 ·", torch.cuda.get_device_name(0), "· PyTorch", torch.__version__)
        experiment(*prepare(), device=torch.device("cuda"))
        return
    data, ids, hashes = prepare()
    check_model(data)
    if baseline(ids, data["val"].tensors[1]):
        print("D0 · 3 seed × 687 validation proqnozu uyğundur.")
    if args.submit:
        submit()
    else:
        print("D1 HAZIR · Təlim başlamayıb.")

if __name__ == "__main__":
    main()
