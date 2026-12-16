import torch
import torch.nn as nn
from pathlib import Path
from torch.nn.utils.rnn import pad_sequence

ROOT = Path(__file__).resolve().parents[2]


def collate_embeddings(clips):
    for clip in clips:
        if clip["embeddings"].shape != (clip["P"], 1024):
            raise ValueError(f"Ölçü yanlışdır: {clip['file_id']}")
    embeddings = [clip["embeddings"] for clip in clips]
    lengths = torch.tensor([clip["P"] for clip in clips])
    labels = torch.tensor([clip["label_id"] for clip in clips], dtype=torch.long)
    x = pad_sequence(embeddings, batch_first=True)
    mask = torch.arange(x.shape[1]) < lengths[:, None]
    return x, mask, labels


class MeanMLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.mlp = nn.Sequential(
            nn.Linear(1024, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 5)
        )

    def forward(self, x, mask):
        counts = mask.sum(dim=1, keepdim=True)
        if (counts == 0).any():
            raise ValueError("Boş səs parçası var.")
        x = x.masked_fill(~mask.unsqueeze(-1), 0.0)
        pooled = x.sum(dim=1) / counts
        return self.mlp(pooled)


def main():
    torch.manual_seed(42)
    torch.set_num_threads(2)
    path = ROOT / "data" / "features" / "yamnet" / "5class-v1" / "tiny_train.pt"
    clips = torch.load(path, map_location="cpu", weights_only=True)

    if len(clips) != 20 or any(c["split"] != "train" for c in clips):
        raise ValueError("20 train səsi gözlənilir.")
    x, mask, labels = collate_embeddings(clips)
    if torch.bincount(labels).tolist() != [4, 4, 4, 4, 4]:
        raise ValueError("Hər sinifdən 4 səs olmalıdır.")

    model = MeanMLP()
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)

    for epoch in range(1, 201):
        model.train()
        optimizer.zero_grad()
        logits = model(x, mask)
        loss = criterion(logits, labels)
        if not torch.isfinite(loss):
            raise ValueError("Loss sonlu deyil.")
        loss.backward()
        optimizer.step()

        model.eval()
        with torch.no_grad():
            logits = model(x, mask)
            train_loss = criterion(logits, labels).item()
            correct = (logits.argmax(dim=1) == labels).sum().item()

        if epoch == 1 or epoch % 10 == 0 or correct == 20:
            print(f"Epoch {epoch} | Train loss {train_loss:.4f} | Düzgün {correct}/20")
        if correct == 20:
            break


if __name__ == "__main__":
    main()