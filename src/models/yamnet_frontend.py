import torch
import torch.nn.functional as F

from pathlib import Path
from src.models.homesound_dataset import (
    read_manifest,
    select_split,
    HomeSoundDataset,
)

MIN_SAMPLES = 15600           #Bir tam giriş üçün: 400 + 95 × 160 = 15600 nümunə
PATCH_HOP_SAMPLES = 7680      #Növbəti girişə addım: 0.48 × 16000 = 7680 nümunə

def pad_waveform(waveform):
    if waveform.ndim != 1 or waveform.numel() == 0:
        raise ValueError("Səs boş olmayan mono tensor olmalıdır.")
    sample_count = waveform.numel()
    extra_samples = max(0, sample_count - MIN_SAMPLES)
    hop_count = (
        extra_samples + PATCH_HOP_SAMPLES - 1
    ) // PATCH_HOP_SAMPLES
    target_length = MIN_SAMPLES + hop_count * PATCH_HOP_SAMPLES
    padding_count = target_length - sample_count
    return F.pad(waveform, (0, padding_count))


def magnitude_spectrogram(waveform):
    padded = pad_waveform(waveform)
    frames = padded.unfold(
        dimension=0,
        size=400,
        step=160,
    )
    window = torch.hann_window(
        400,
        periodic=True,
        dtype=frames.dtype,
        device=frames.device,
    )
    windowed_frames = frames * window
    spectrum = torch.fft.rfft(windowed_frames, n=512, dim=-1)
    magnitude = spectrum.abs()
    return magnitude



def main():
    root = Path(__file__).resolve().parents[2]
    manifest_path = root / "manifest" / "data_manifest.csv"
    records = read_manifest(manifest_path)
    train_records = select_split(records, "train")
    train_dataset = HomeSoundDataset(train_records, root)
    waveform, label_id = train_dataset[0]
    print("Səs:", train_records[0]["file_id"])
    print("Sinif nömrəsi:", label_id)
    padded = pad_waveform(waveform)
    print("Əvvəlki nümunə sayı:", waveform.numel())
    print("Hazırlanmış nümunə sayı:", padded.numel())
    print("Əlavə olunan sıfır sayı:", padded.numel() - waveform.numel())
    spectrogram = magnitude_spectrogram(waveform)
    print("Spektroqramın ölçüsü:", spectrogram.shape)
    print("Spektroqramın tipi:", spectrogram.dtype)
    print("Səsin ən böyük mütləq qiyməti:", waveform.abs().max().item())
    print("Spektroqramın ən böyük qiyməti:", spectrogram.max().item())
    print("Bütün qiymətlər sonludur:", torch.isfinite(spectrogram).all().item())

if __name__ == "__main__":
    main()