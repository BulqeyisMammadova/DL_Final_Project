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


def hz_to_mel(frequencies):
    return 1127.0 * torch.log1p(frequencies / 700.0)

def mel_filterbank():
    frequencies = torch.linspace(
        0.0, 8000.0, 257, dtype=torch.float64
    )
    mel_frequencies = hz_to_mel(frequencies)
    limits_hz = torch.tensor(
        [125.0, 7500.0], dtype=torch.float64
    )
    limits_mel = hz_to_mel(limits_hz)
    edges = torch.linspace(
        limits_mel[0], limits_mel[1], 66, dtype=torch.float64
    )
    weights = torch.zeros(257, 64, dtype=torch.float64)
    for band in range(64):
        left = edges[band]
        center = edges[band + 1]
        right = edges[band + 2]
        rising = (mel_frequencies - left) / (center - left)
        falling = (right - mel_frequencies) / (right - center)
        weights[:, band] = torch.minimum(rising, falling).clamp_min(0.0)
    weights[0, :] = 0.0
    return weights.float()


def to_log_mel(mel_spectrogram):
    return torch.log(mel_spectrogram + 0.001)



def make_patches(log_mel):
    if log_mel.ndim != 2 or log_mel.shape[1] != 64:
        raise ValueError("Log-mel ölçüsü [zaman, 64] olmalıdır.")
    if log_mel.shape[0] < 96:
        raise ValueError("Ən azı 96 zaman çərçivəsi lazımdır.")
    patches = log_mel.unfold(
        dimension=0,
        size=96,
        step=48,
    )
    patches = patches.permute(0, 2, 1)
    return patches.contiguous()





def batch_to_patches(waveforms, lengths):
    if waveforms.ndim != 2 or waveforms.shape[0] == 0:
        raise ValueError("Boş olmayan [batch, samples] ölçülü tensor lazımdır.")
    mel_weights = mel_filterbank().to(waveforms)
    all_patches = []
    patch_counts = []
    for waveform, length in zip(waveforms, lengths, strict=True):
        length = int(length)
        if not 0 < length <= waveform.numel():
            raise ValueError("Səsin uzunluğu düzgün deyil.")
        waveform = waveform[:length]
        spectrogram = magnitude_spectrogram(waveform)
        mel_spectrogram = spectrogram @ mel_weights
        log_mel = to_log_mel(mel_spectrogram)
        patches = make_patches(log_mel)
        all_patches.append(patches)
        patch_counts.append(patches.shape[0])
    return torch.cat(all_patches, dim=0), patch_counts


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

    mel_weights = mel_filterbank().to(spectrogram)
    mel_spectrogram = spectrogram @ mel_weights
    print("Mel filtrinin ölçüsü:", mel_weights.shape)
    print("Mel spektroqramının ölçüsü:", mel_spectrogram.shape)
    print("Mel qiymətləri sonludur:",
          torch.isfinite(mel_spectrogram).all().item())


    log_mel = to_log_mel(mel_spectrogram)
    print("Log-mel ölçüsü:", log_mel.shape)
    print("Log-mel minimum:", log_mel.min().item())
    print("Log-mel maksimum:", log_mel.max().item())
    print("Log-mel qiymətləri sonludur:",
          torch.isfinite(log_mel).all().item())

    patches = make_patches(log_mel)
    print("Parçaların ölçüsü:", patches.shape)
    print("Bir parçanın ölçüsü:", patches[0].shape)
    print("İlk parça düzgün seçilib:",
          torch.equal(patches[0], log_mel[:96]))

if __name__ == "__main__":
    main()