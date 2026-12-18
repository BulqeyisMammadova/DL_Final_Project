"""Install only the three pinned local assets omitted from Git, without overwriting files."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import sys

ASSETS = {
    "pc/app.html": "a324c04c3635c1a04231cdcf32c54229bb1fd4226534882afaba84c8f43a6835",
    "pc/setup.html": "ea11730bf4057369f9a90dfb1ce03717c097790aaa100bf57c4e2cdfeacea51c",
    "pc/doorbell.wav": "b699ca23d0acce702d690b16dd0534e67fa5cc6b3403c5cff5f4702828558517"
}


def install(archive, root):
    pending = {}
    with ZipFile(archive) as package:
        for name, expected in ASSETS.items():
            entry = package.getinfo(name)
            if entry.file_size > 24_000_000:
                raise ValueError(f"Unexpected size for {name}")
            data = package.read(entry)
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"Release does not match this branch ({name})")
            target = root / name
            if target.exists():
                if sha256(target.read_bytes()).hexdigest() != expected:
                    raise FileExistsError(f"Move the existing {name} before importing this release")
            else:
                pending[target] = data
    for target, data in pending.items():
        with target.open("xb") as f:
            f.write(data)
    print("HomeSound V3.4 Balans+Fon assets verified. Open BASLA.cmd.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python import_release.py <path to HomeSound_BalansFon_V34.zip>")
    install(Path(sys.argv[1]), Path(__file__).resolve().parent)
