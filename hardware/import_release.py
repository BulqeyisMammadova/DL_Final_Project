"""Verify the runtime assets and optional desktop report before installation."""
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
import os
import sys

ASSETS = {
    "pc/app.html": "ef0a5d293e91fa22e38241cddcc7d1be018395ed58e60d0778b830fc76ad8b9c",
    "pc/setup.html": "ea11730bf4057369f9a90dfb1ce03717c097790aaa100bf57c4e2cdfeacea51c",
    "pc/doorbell.wav": "b699ca23d0acce702d690b16dd0534e67fa5cc6b3403c5cff5f4702828558517"
}
# Approved 90% report revisions, distributed as local assets with the Windows ZIP.
REPORTS = {
    "7b376f08b281f1e0159e2b75229deafc9ced9c2e0a146951b7b16cfc65d002d4",
    "da3343c27c0d42f086f527e0925d6c69c09e85542b40650168bcf203a1dfc4c2",
}
PREVIOUS = {
    "5046cc0ad7049c5586ed47a009a4c66d1caada252e2b586547154ef16527d6fd",
    "a324c04c3635c1a04231cdcf32c54229bb1fd4226534882afaba84c8f43a6835",
    "6e38b8b536029ad9a1b2ab633adeab90a8beebe42bb3e2838d10e02b79111047",
    "bc592f7bf3748c8f3da5da23cc4427a31b7a8fb967983b353b1c18a41cfdc266",
}


def upgrade_dashboard(path, old, new=None):
    prior = sha256(old).hexdigest()
    if path.is_symlink() or prior not in PREVIOUS:
        raise RuntimeError("Panel dəyişdirilmədi. HomeSound_Bark_90.zip faylını ayrıca qovluğa çıxar.")
    if new is None:
        # All released dashboards share this exact segment. No Node or download needed.
        marker = b'<pre id="license">'
        template = path.with_name("index.html").read_text(encoding="utf-8").encode()
        client = path.with_name("bark-client.js").read_text(encoding="utf-8").encode()
        start, end = old.index(marker), old.rindex(b"<script>")
        # Migrate the embedded live decision in the verified legacy worker.
        # The complete new dashboard hash is checked before any replacement.
        assets = old[start:end].replace(b"live:[0,.5,.9,.85,.75]", b"live:[0,.5,.9,.85,.9]", 1)
        new = (template[:template.index(marker)] + assets +
               template[template.rindex(b"<script>"):].replace(b"__APP__", client))
    if sha256(new).hexdigest() != ASSETS["pc/app.html"]:
        raise RuntimeError("Panel yoxlamadan keçmədi. Mövcud fayl dəyişdirilmədi.")
    backup = path.with_name("app.html.backup-" + prior[:12])
    if not backup.exists():
        with backup.open("xb") as out:
            out.write(old)
    if backup.is_symlink() or backup.read_bytes() != old:
        raise RuntimeError("Ehtiyat nüsxə fərqlidir. Panel dəyişdirilmədi.")
    tmp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
            out.write(new)
            out.flush()
            os.fsync(out.fileno())
        if path.is_symlink() or path.read_bytes() != old:
            raise RuntimeError("Panel yeniləmə zamanı dəyişdi.")
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    print("Bark paneli hazırdır. Əvvəlki panel saxlandı.", backup.name)


def install(archive, root):
    pending = {}
    upgrade = None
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
                old = target.read_bytes()
                value = sha256(old).hexdigest()
                if name == "pc/app.html" and value in PREVIOUS:
                    upgrade = target, old, data
                elif value != expected:
                    raise FileExistsError(f"Move the existing {name} before importing this release")
            else:
                pending[target] = data
        report = root / "results.html"
        if "results.html" in package.namelist() and not report.exists() and not report.is_symlink():
            entry = package.getinfo("results.html")
            if entry.file_size > 2_000_000:
                raise ValueError("Unexpected size for results.html")
            data = package.read(entry)
            if sha256(data).hexdigest() not in REPORTS:
                raise ValueError("Unknown HomeSound results.html")
            pending[report] = data
    for target, data in pending.items():
        with target.open("xb") as f:
            f.write(data)
    if upgrade:
        upgrade_dashboard(*upgrade)
    print("HomeSound V3.4.3 Bark Balans+Fon assets verified. Open BASLA.cmd.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python import_release.py <path to HomeSound_Bark_90.zip>")
    install(Path(sys.argv[1]), Path(__file__).resolve().parent)
