
from pathlib import Path

import pandas as pd
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]


def validate_audio(manifest_path):
    manifest = pd.read_csv(ROOT / manifest_path)

    errors = []

    print(f"\nChecking: {manifest_path}")

    for path in manifest["path"]:
        audio_path = ROOT / path

        try:
            info = sf.info(audio_path)

            if info.samplerate != 16000:
                errors.append((path, "Invalid sample rate"))

            if info.channels != 1:
                errors.append((path, "Not mono"))

            if info.frames <= 0:
                errors.append((path, "Empty audio"))

        except Exception as e:
            errors.append((path, str(e)))

    print("Total files:", len(manifest))
    print("Errors:", len(errors))

    for error in errors[:20]:
        print(error)

    if not errors:
        print("Audio format validation: PASSED")
    else:
        print("Audio format validation: FAILED")

    return len(errors)


if __name__ == "__main__":
    data_errors = validate_audio(
        "manifest/data_manifest.csv"
    )

    noise_errors = validate_audio(
        "manifest/noise_manifest.csv"
    )

    if data_errors + noise_errors:
        raise SystemExit(1)
