import h5py
import torch
import torch.nn as nn
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@torch.no_grad()
def load_block(file, name, stride=1):
    depthwise = name.endswith("depthwise_conv")
    key = "depthwise_kernel:0" if depthwise else "kernel:0"
    kernel = torch.from_numpy(file[f"{name}/{name}/{key}"][()])

    size, _, channels, filters = kernel.shape

    if depthwise:
        kernel = kernel.permute(2, 3, 0, 1)
        groups = channels
        filters = channels
    else:
        kernel = kernel.permute(3, 2, 0, 1)
        groups = 1

    padding = (0, 1, 0, 1) if stride == 2 else size // 2

    conv = nn.Conv2d(
        channels,
        filters,
        size,
        stride=stride,
        groups=groups,
        bias=False
    )

    conv.weight.copy_(kernel)

    stats = file[f"{name}/bn/{name}/bn"]

    bn = nn.BatchNorm2d(filters, eps=1e-4)
    bn.weight.fill_(1.0)
    bn.bias.copy_(torch.from_numpy(stats["beta:0"][()]))
    bn.running_mean.copy_(torch.from_numpy(stats["moving_mean:0"][()]))
    bn.running_var.copy_(torch.from_numpy(stats["moving_variance:0"][()]))

    return nn.Sequential(
        nn.ZeroPad2d(padding),
        conv,
        bn,
        nn.ReLU()
    )



class YAMNetEncoder(nn.Module):
    def __init__(self, path=ROOT / "checkpoints" / "yamnet.h5"):
        super().__init__()

        with h5py.File(path, "r") as file:
            layers = [load_block(file, "layer1/conv", 2)]

            for i in range(2, 15):
                stride = 2 if i in (3, 5, 7, 13) else 1

                layers.append(
                    load_block(file, f"layer{i}/depthwise_conv", stride)
                )

                layers.append(
                    load_block(file, f"layer{i}/pointwise_conv")
                )

        self.layers = nn.Sequential(*layers)
        self.requires_grad_(False)
        self.eval()


    def train(self, mode=True):
        return super().train(False)


    def forward(self, patches):
        if patches.ndim != 3 or patches.shape[1:] != (96, 64):
            raise ValueError("Giriş ölçüsü [P, 96, 64] olmalıdır.")

        x = self.layers(patches.unsqueeze(1))

        return x.mean(dim=(2, 3))



def test_real_audio():
    from src.models.homesound_dataset import (
        read_manifest,
        select_split,
        HomeSoundDataset,
    )
    from src.models.audio_batch import collate_audio
    from src.models.yamnet_frontend import batch_to_patches

    manifest_path = ROOT / "manifest" / "data_manifest.csv"
    records = read_manifest(manifest_path)
    train_records = select_split(records, "train")

    train_dataset = HomeSoundDataset(train_records, ROOT)

    waveform, label_id = train_dataset[0]

    waveforms, lengths, labels = collate_audio(
        [(waveform, label_id)]
    )

    patches, counts = batch_to_patches(waveforms, lengths)

    encoder = YAMNetEncoder()

    with torch.no_grad():
        embeddings = encoder(patches)

    print("Səs:", train_records[0]["file_id"])
    print("Sinif:", train_records[0]["label"])
    print("Parça sayı:", counts)
    print("Embedding ölçüsü:", embeddings.shape)
    print("Minimum:", embeddings.min().item())
    print("Maksimum:", embeddings.max().item())
    print("Ortalama:", embeddings.mean().item())
    print("Qiymətlər sonludur:", torch.isfinite(embeddings).all().item())

def main():
    from src.models.audio_batch import collate_audio
    from src.models.yamnet_frontend import batch_to_patches

    encoder = YAMNetEncoder()

    batch = [
        (torch.randn(80000), 0),
        (torch.randn(15600), 4)
    ]

    waveforms, lengths, _ = collate_audio(batch)

    patches, counts = batch_to_patches(waveforms, lengths)

    with torch.no_grad():
        embeddings = encoder(patches)

    print("Parça sayı:", counts)
    print("Embedding ölçüsü:", embeddings.shape)
    print("Qiymətlər sonludur:", torch.isfinite(embeddings).all().item())
    print("Encoder dondurulub:", not any(p.requires_grad for p in encoder.parameters()))



if __name__ == "__main__":
    main()