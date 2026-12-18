
import random
from pathlib import Path

import torch
import torch.nn as nn
import pandas as pd

from src.models.cnn_clip import HomeSoundClipCNN
from src.models.homesound_dataset import HomeSoundDataset
from src.models.audio_batch import collate_audio


ROOT = Path(__file__).resolve().parents[2]

SEED = 42
SAMPLES_PER_CLASS = 4
EPOCHS = 100
LEARNING_RATE = 0.001


def set_seed(seed):
    random.seed(seed)
    torch.manual_seed(seed)


def create_tiny_dataset():
    manifest = pd.read_csv(
        ROOT / "manifest/data_manifest.csv"
    )

    train = manifest[manifest["split"] == "train"]

    selected = []

    for label_id in range(5):
        class_samples = train[
            train["label_id"] == label_id
        ]

        samples = class_samples.sample(
            n=SAMPLES_PER_CLASS,
            random_state=SEED
        )

        selected.append(samples)

    tiny_manifest = pd.concat(
        selected,
        ignore_index=True
    )

    print("\nSelected samples:")

    print(
        tiny_manifest.groupby("label").size()
    )

    records = tiny_manifest.to_dict("records")

    dataset = HomeSoundDataset(
        records,
        ROOT
    )

    batch = [
        dataset[i]
        for i in range(len(dataset))
    ]

    waveforms, lengths, labels = collate_audio(batch)

    return waveforms, lengths, labels


def main():
    set_seed(SEED)

    torch.set_num_threads(2)

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    model = HomeSoundClipCNN(
        num_classes=5
    ).to(device)

    waveforms, lengths, labels = create_tiny_dataset()

    waveforms = waveforms.to(device)
    labels = labels.to(device)

    criterion = nn.CrossEntropyLoss()

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=LEARNING_RATE
    )

    print("\nDevice:", device)
    print("Dataset size:", len(labels))
    print("Waveforms:", waveforms.shape)
    print("Audio lengths:", lengths.tolist())
    print("\nStarting real tiny overfit test...\n")

    for epoch in range(1, EPOCHS + 1):

        model.train()

        optimizer.zero_grad()

        outputs = model(waveforms, lengths)

        loss = criterion(outputs, labels)

        loss.backward()
        optimizer.step()

        predictions = outputs.argmax(dim=1)

        accuracy = (
            predictions == labels
        ).float().mean().item()

        if epoch == 1 or epoch % 5 == 0:
            print(
                f"Epoch {epoch:03d}/{EPOCHS} | "
                f"Loss: {loss.item():.4f} | "
                f"Accuracy: {accuracy * 100:.1f}%"
            )

    model.eval()

    with torch.no_grad():

        outputs = model(waveforms, lengths)

        predictions = outputs.argmax(dim=1)

        accuracy = (
            predictions == labels
        ).float().mean().item()

        final_loss = criterion(
            outputs, labels
        ).item()

    print("\nFinal results:")
    print("Labels:", labels.cpu().tolist())
    print("Predictions:", predictions.cpu().tolist())
    print(f"Final loss: {final_loss:.4f}")
    print(f"Final accuracy: {accuracy * 100:.1f}%")

    if accuracy == 1.0:
        print("Real tiny overfit test: PASSED")
    else:
        print("Real tiny overfit test: NEEDS REVIEW")


if __name__ == "__main__":
    main()
