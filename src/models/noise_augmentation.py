import numpy as np

AUGMENTATION_SEED = 42
SNR_LEVELS = (0, 10, 20)
AUGMENTATION_RATIO = 0.5
EPS = 1e-8


def rms(x):
    x = np.asarray(x, dtype=np.float64)
    return float(np.sqrt(np.mean(x ** 2)))


def prepare_noise(noise, length, rng):
    noise = np.asarray(noise, dtype=np.float32)

    if noise.ndim != 1 or noise.size == 0:
        raise ValueError("Noise must be non-empty mono audio")

    if not np.isfinite(noise).all():
        raise ValueError("Non-finite noise")

    if len(noise) < length:
        repeats = int(np.ceil(length / len(noise)))
        noise = np.tile(noise, repeats)

    max_start = len(noise) - length
    start = int(rng.integers(0, max_start + 1))

    return noise[start:start + length].copy()


def mix_at_snr(signal, noise, snr_db, rng):
    signal = np.asarray(signal, dtype=np.float32)

    if signal.ndim != 1 or signal.size == 0:
        raise ValueError("Signal must be non-empty mono audio")

    if not np.isfinite(signal).all():
        raise ValueError("Non-finite signal")

    noise = prepare_noise(noise, len(signal), rng)

    signal_rms = rms(signal)
    noise_rms = rms(noise)

    if signal_rms <= EPS:
        raise ValueError("Silent signal")

    if noise_rms <= EPS:
        raise ValueError("Silent noise")

    scale = signal_rms / (
        noise_rms * 10 ** (snr_db / 20)
    )

    scaled_noise = noise * scale
    mixed = signal + scaled_noise

    peak = float(np.max(np.abs(mixed)))
    gain = min(1.0, 0.99 / max(peak, EPS))

    mixed = mixed * gain

    actual_snr = 20 * np.log10(
        rms(signal * gain) /
        rms(scaled_noise * gain)
    )

    if not np.isfinite(mixed).all():
        raise ValueError("Non-finite mixed audio")

    if abs(actual_snr - snr_db) > 0.01:
        raise ValueError("SNR mismatch")

    metadata = {
        "target_snr_db": float(snr_db),
        "actual_snr_db": float(actual_snr),
        "signal_rms": signal_rms,
        "noise_rms": noise_rms,
        "noise_scale": float(scale),
        "peak_before_normalization": peak,
        "normalization_gain": gain,
        "peak_after_normalization": float(
            np.max(np.abs(mixed))
        ),
    }

    return mixed.astype(np.float32), metadata
