import json
import random
import torch
from pathlib import Path
from torch.utils.data import DataLoader

from src.models.homesound_dataset import read_manifest, select_split, HomeSoundDataset
from src.models.audio_batch import collate_audio
from src.models.yamnet_frontend import batch_to_patches
from src.models.yamnet_encoder import YAMNetEncoder

ROOT = Path(__file__).resolve().parents[2]


def select_tiny_train(records):
    train_records = select_split(records, "train")
    rng = random.Random(42)
    selected = []

    with (ROOT / "configs" / "class_map.json").open(encoding="utf-8-sig") as file:
        class_map = json.load(file)

    if set(class_map.values()) != set(range(5)):
        raise ValueError("5 sinifli class_map lazımdır.")

    for label, label_id in class_map.items():
        candidates = []

        for record in train_records:
            if int(record["label_id"]) == label_id and (ROOT / record["path"]).is_file():
                candidates.append(record)

        if len(candidates) < 4:
            raise ValueError(f"{label} üçün 4 səs tapılmadı.")

        selected.extend(rng.sample(candidates, 4))
        print(label, 4)

    rng.shuffle(selected)
    return selected



@torch.no_grad()
def main():
    records = read_manifest(ROOT / "manifest" / "data_manifest.csv")
    selected = select_tiny_train(records)

    dataset = HomeSoundDataset(selected, ROOT)

    loader = DataLoader(
        dataset,
        batch_size=4,
        shuffle=False,
        collate_fn=collate_audio
    )

    encoder = YAMNetEncoder()
    clips = []

    for waveforms, lengths, labels in loader:
        patches, counts = batch_to_patches(waveforms, lengths)

        vectors = torch.cat([
            encoder(part) for part in patches.split(32)
        ])

        if not torch.isfinite(vectors).all():
            raise ValueError("Embedding daxilində NaN və ya Inf var.")

        for emb, label in zip(vectors.split(counts), labels, strict=True):
            record = selected[len(clips)]

            clips.append({
                "file_id": record["file_id"],
                "label_id": int(label),
                "split": record["split"],
                "P": emb.shape[0],
                "embeddings": emb.clone()
            })

    output = ROOT / "data" / "features" / "yamnet" / "5class-v1" / "tiny_train.pt"

    output.parent.mkdir(parents=True, exist_ok=True)

    torch.save(clips, output)

    print("Səs sayı:", len(clips))
    print("İlk səsin ölçüsü:", clips[0]["embeddings"].shape)
    print("Saxlanıldı:", output)



if __name__ == "__main__":
    main()