import numpy as np
import pytest

from src.models.noise_augmentation import (
    mix_at_snr,
    prepare_noise,
)


@pytest.mark.parametrize("snr", [0, 10, 20])
def test_target_snr(snr):
    rng = np.random.default_rng(42)

    signal = rng.normal(0, 0.1, 16000)
    noise = rng.normal(0, 0.1, 16000)

    mixed, meta = mix_at_snr(
        signal, noise, snr, rng
    )

    assert mixed.shape == signal.shape
    assert np.isfinite(mixed).all()
    assert abs(meta["actual_snr_db"] - snr) < 0.01


def test_short_noise():
    rng = np.random.default_rng(42)
    noise = np.ones(1000)

    result = prepare_noise(noise, 16000, rng)

    assert len(result) == 16000


def test_long_noise():
    rng = np.random.default_rng(42)
    noise = np.arange(32000, dtype=np.float32)

    result = prepare_noise(noise, 16000, rng)

    assert len(result) == 16000


def test_clipping_protection():
    rng = np.random.default_rng(42)
    signal = np.ones(16000) * 0.9
    noise = np.ones(16000) * 0.9

    mixed, meta = mix_at_snr(
        signal, noise, 0, rng
    )

    assert np.max(np.abs(mixed)) <= 1.0
    assert meta["normalization_gain"] < 1.0


def test_reproducibility():
    signal = np.ones(16000) * 0.1
    noise = np.linspace(-0.5, 0.5, 32000)

    a, _ = mix_at_snr(
        signal, noise, 10,
        np.random.default_rng(42)
    )

    b, _ = mix_at_snr(
        signal, noise, 10,
        np.random.default_rng(42)
    )

    assert np.array_equal(a, b)


def test_silent_signal():
    with pytest.raises(ValueError):
        mix_at_snr(
            np.zeros(16000),
            np.ones(16000),
            10,
            np.random.default_rng(42)
        )


def test_silent_noise():
    with pytest.raises(ValueError):
        mix_at_snr(
            np.ones(16000),
            np.zeros(16000),
            10,
            np.random.default_rng(42)
        )


def test_nonfinite_audio():
    with pytest.raises(ValueError):
        mix_at_snr(
            np.array([np.nan, 0.1]),
            np.ones(2),
            10,
            np.random.default_rng(42)
        )
