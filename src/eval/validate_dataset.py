
from pathlib import Path
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]


def validate_dataset(manifest_path, audio_dir):
    manifest = pd.read_csv(ROOT / manifest_path)

    expected = {
        (ROOT / str(path)).resolve()
        for path in manifest["path"]
    }

    actual = {
        path.resolve()
        for path in (ROOT / audio_dir).rglob("*.wav")
    }

    missing = expected - actual
    extra = actual - expected

    print(f"\nManifest: {manifest_path}")
    print("Manifest rows:", len(manifest))
    print("Unique manifest paths:", len(expected))
    print("Actual WAV files:", len(actual))
    print("Missing files:", len(missing))
    print("Extra files:", len(extra))

    if missing:
        print("\nMissing files:")
        for path in sorted(missing)[:20]:
            print(path)

    if extra:
        print("\nExtra files:")
        for path in sorted(extra)[:30]:
            print(path.name)

    if not missing:
        print("All manifest audio files are available.")
    else:
        print("Dataset validation: FAILED")


def main():
    validate_dataset(
        "manifest/data_manifest.csv",
        "data/processed/wav16k"
    )

    validate_dataset(
        "manifest/noise_manifest.csv",
        "data/processed/noise16k"
    )


if __name__ == "__main__":
    main()
