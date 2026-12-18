"""Small deterministic CPU-only checks for the training data boundary."""

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import torch
from torch.utils.data import DataLoader

from src.models.attention_mlp import AttentionMLP
from src.models.audio_batch import collate_audio
from src.models.homesound_dataset import HomeSoundDataset
from src.models.mean_mlp import MeanMLP, collate_embeddings

ROOT = Path(__file__).resolve().parents[1]
LABELS = ["other", "door_knock", "doorbell", "alarm", "baby_cry"]


def test_loader_five_classes_and_padding(tmp_path):
    assert json.loads((ROOT / "configs/class_map.json").read_bytes()) == dict(
        zip(LABELS, range(5))
    )
    rows = []
    for i, label in enumerate(LABELS):
        name = label + ".wav"
        sf.write(tmp_path / name, np.full(7 + i, 0.25, dtype=np.float32), 16000)
        rows.append(dict(path=name, label_id=str(i)))
    ds = HomeSoundDataset(rows, tmp_path)
    batch = next(iter(DataLoader(ds, batch_size=5, collate_fn=collate_audio)))
    x, length, y = batch
    assert x.shape == (5, 11) and x.dtype == torch.float32
    assert length.tolist() == list(range(7, 12)) and y.tolist() == list(range(5))
    for signal, n in zip(x, length):
        assert (signal[:n] == 0.25).all() and not signal[n:].any()


@pytest.mark.parametrize("rate,channels", [(8000, 1), (16000, 2)])
def test_wrong_audio_format(tmp_path, rate, channels):
    sf.write(tmp_path / "input.wav", np.zeros((16, channels)), rate)
    with pytest.raises(ValueError):
        HomeSoundDataset([dict(path="input.wav", label_id=1)], tmp_path)[0]


@pytest.mark.parametrize("head", [MeanMLP, AttentionMLP])
def test_mask_and_output(head):
    rng = torch.Generator().manual_seed(42)
    rows = [
        dict(
            P=n,
            label_id=n - 1,
            file_id=str(n),
            embeddings=torch.randn(n, 1024, generator=rng),
        )
        for n in range(1, 6)
    ]
    x, mask, labels = collate_embeddings(rows)
    assert mask.dtype == torch.bool and mask.sum(1).tolist() == [1, 2, 3, 4, 5]
    assert labels.tolist() == list(range(5))
    model = head().eval()
    with torch.inference_mode():
        expected = model(x, mask)
        assert expected.shape == (5, 5) and torch.isfinite(expected).all()
        x[~mask] = 1e4
        torch.testing.assert_close(model(x, mask), expected)
        if head is AttentionMLP:
            _, weights = model(x, mask, return_weights=True)
            assert not weights[~mask].any()
            torch.testing.assert_close(weights.sum(1), torch.ones(5))
        mask[1] = False
        with pytest.raises(ValueError):
            model(x, mask)
