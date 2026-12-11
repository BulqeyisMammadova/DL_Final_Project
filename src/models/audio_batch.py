import torch
from torch.nn.utils.rnn import pad_sequence

from pathlib import Path
from torch.utils.data import DataLoader
from src.models.homesound_dataset import (
    read_manifest,
    select_split,
    HomeSoundDataset,
)

def collate_audio(batch):
    waveforms = []
    labels = []
    for audio_tensor, label_id in batch:
        waveforms.append(audio_tensor)
        labels.append(label_id)
    lengths = torch.tensor(
        [len(waveform) for waveform in waveforms],
        dtype=torch.long,
    )
    padded_waveforms = pad_sequence(
        waveforms,
        batch_first=True,
        padding_value=0.0,
    )
    labels = torch.tensor(labels, dtype=torch.long)
    return padded_waveforms, lengths, labels



def main():
    root = Path(__file__).resolve().parents[2]
    manifest_path = root / "manifest" / "data_manifest.csv"
    records = read_manifest(manifest_path)
    train_records = select_split(records, "train")
    train_dataset = HomeSoundDataset(train_records, root)
    generator = torch.Generator().manual_seed(42)
    train_loader = DataLoader(
        train_dataset,
        batch_size=8,
        shuffle=True,
        collate_fn=collate_audio,
        num_workers=0,
        generator=generator,
    )
    waveforms, lengths, labels = next(iter(train_loader))
    print("Train səs sayı:", len(train_dataset))
    print("Batch sayı:", len(train_loader))
    print("İlk batch ölçüsü:", waveforms.shape)
    print("Səslərin məlumat tipi:", waveforms.dtype)
    print("Əsl uzunluqlar:", lengths)
    print("Siniflər:", labels)

    val_records = select_split(records, "val")
    val_dataset = HomeSoundDataset(val_records, root)

    val_loader = DataLoader(
        val_dataset,
        batch_size=8,
        shuffle=False,
        collate_fn=collate_audio,
        num_workers=0,
    )

    val_waveforms, val_lengths, val_labels = next(iter(val_loader))

    print("\nValidation yoxlaması:")
    print("Validation səs sayı:", len(val_dataset))
    print("Validation batch sayı:", len(val_loader))
    print("İlk batch ölçüsü:", val_waveforms.shape)
    print("Əsl uzunluqlar:", val_lengths)
    print("Siniflər:", val_labels)

if __name__ == "__main__":
    main()