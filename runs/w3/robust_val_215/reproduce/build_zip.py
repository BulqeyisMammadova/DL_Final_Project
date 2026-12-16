"""Reassemble the exact W3 job 215 Python zip application without queuing a Slurm job."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = json.loads((ROOT / "source_archives.json").read_text(encoding="utf-8"))
FILES = {
    "__main__.py": ROOT / "reproduce/__main__.py",
    "C0_42.csv": ROOT / "C0_seed42/predictions_robust_val.csv",
    "score_robust.py": ROOT / "reproduce/score_robust.py",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("W3_Noise_Val.zip"))
    target = parser.parse_args().output
    with target.open("xb") as out:
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, path in FILES.items():
                info = zipfile.ZipInfo(name, tuple(SOURCE["zip_dates"][name]))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, path.read_bytes().replace(b"\r\n", b"\n"))
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(target, digest)
    if digest != SOURCE["W3_Noise_Val.zip"]:
        print("Archive bytes differ. Check ZIP compression and compare all three source files.")


if __name__ == "__main__":
    main()
