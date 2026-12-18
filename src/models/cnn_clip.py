
import torch
import torch.nn as nn

from src.models.cnn import HomeSoundCNN
from src.models.yamnet_frontend import (
    magnitude_spectrogram,
    mel_filterbank,
    to_log_mel,
    make_patches,
)


class HomeSoundClipCNN(nn.Module):
    def __init__(self, num_classes=5):
        super().__init__()

        self.cnn = HomeSoundCNN(num_classes)

        self.register_buffer(
            "mel_weights",
            mel_filterbank()
        )

    def waveform_to_patches(self, waveform):
        spectrogram = magnitude_spectrogram(waveform)

        mel = spectrogram @ self.mel_weights

        log_mel = to_log_mel(mel)

        patches = make_patches(log_mel)

        return patches.unsqueeze(1)

    def forward(self, waveforms, lengths):
        all_patches = []
        patch_counts = []

        for waveform, length in zip(waveforms, lengths):
            # Remove batch padding
            waveform = waveform[:int(length)]

            patches = self.waveform_to_patches(waveform)

            all_patches.append(patches)
            patch_counts.append(patches.shape[0])

        # Combine patches from all audio clips
        patches = torch.cat(all_patches, dim=0)

        # Patch-level predictions
        patch_logits = self.cnn(patches)

        # Separate predictions by audio clip
        clip_groups = torch.split(
            patch_logits,
            patch_counts,
            dim=0
        )

        # Mean logit aggregation
        clip_logits = torch.stack([
            group.mean(dim=0)
            for group in clip_groups
        ])

        return clip_logits


if __name__ == "__main__":
    torch.manual_seed(42)

    model = HomeSoundClipCNN()

    waveforms = torch.randn(3, 80000)

    lengths = torch.tensor([
        32000,
        80000,
        48000
    ])

    output = model(waveforms, lengths)

    print("Waveforms:", waveforms.shape)
    print("Lengths:", lengths)
    print("Clip output:", output.shape)
    print("Finite outputs:", torch.isfinite(output).all().item())

    labels = torch.tensor([1, 3, 4])

    criterion = nn.CrossEntropyLoss()
    loss = criterion(output, labels)

    loss.backward()

    print("Loss:", loss.item())
    print("Backward pass: OK")
