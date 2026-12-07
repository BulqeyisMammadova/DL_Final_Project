
import torch
import torch.nn as nn

from src.models.cnn_clip import HomeSoundClipCNN


def create_synthetic_dataset():
    sample_rate = 16000
    t = torch.arange(sample_rate) / sample_rate

    frequencies = [250, 500, 1000, 2000, 4000]

    waveforms = []
    labels = []

    for label, frequency in enumerate(frequencies):
        for _ in range(2):
            waveform = 0.8 * torch.sin(
                2 * torch.pi * frequency * t
            )

            waveform += 0.01 * torch.randn_like(waveform)

            waveforms.append(waveform)
            labels.append(label)

    waveforms = torch.stack(waveforms)

    lengths = torch.full(
        (len(waveforms),),
        waveforms.shape[1],
        dtype=torch.long
    )

    labels = torch.tensor(labels, dtype=torch.long)

    return waveforms, lengths, labels


def main():
    torch.manual_seed(42)

    model = HomeSoundClipCNN(num_classes=5)

    waveforms, lengths, labels = create_synthetic_dataset()

    criterion = nn.CrossEntropyLoss()

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=0.001
    )

    epochs = 50

    print("Device: CPU")
    print("Dataset size:", len(labels))
    print("Starting tiny overfit test...\n")

    for epoch in range(1, epochs + 1):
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
                f"Epoch {epoch:02d}/{epochs} | "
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

        final_loss = criterion(outputs, labels).item()

    print("\nFinal results:")
    print("Labels:", labels.tolist())
    print("Predictions:", predictions.tolist())
    print(f"Final loss: {final_loss:.4f}")
    print(f"Final accuracy: {accuracy * 100:.1f}%")

    if accuracy >= 0.95:
        print("Tiny overfit test: PASSED")
    else:
        print("Tiny overfit test: NEEDS REVIEW")


if __name__ == "__main__":
    main()
