"""Build the standalone Windows Wi-Fi probe from the pinned W4 wireless release."""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
HARDWARE = HERE.parent
SETUP_SHA = "ea11730bf4057369f9a90dfb1ce03717c097790aaa100bf57c4e2cdfeacea51c"


def setup_page():
    source = HARDWARE / "pc" / "setup.html"
    if not source.is_file():
        raise FileNotFoundError("Run hardware/import_release.py with HomeSound_WiFi_MQTT.zip first.")
    html = source.read_text(encoding="utf-8")
    if sha256(html.encode()).hexdigest() != SETUP_SHA:
        raise ValueError("Unexpected setup page. Check the Wi-Fi release before packaging.")

    # The shared USB picker changes backlink.hidden during port selection.
    # Keep that element even though there is no main app in this package.
    status = ('<div id="wifiStatus" role="status" style="padding:13px 18px;'
              'border-radius:12px;border:1px solid #cde1df;background:white;'
              'margin:12px 0;font-weight:600">Wi-Fi yoxlanılır…</div>')
    html = html.replace("<article>", status + "<article>", 1)
    html = html.replace('<a id="backlink" href="./">← Əsas səhifəyə qayıt</a>',
                        '<a id="backlink" href="#wifiStatus">Wi-Fi vəziyyətinə bax</a>')
    html = html.replace('id="finish" href="./"', 'id="finish" href="#wifiStatus"')
    html = html.replace("Əsas səhifəyə qayıt", "Bağlantını yoxla")

    # Only change the completion message in the pinned inline JavaScript.
    start = html.index(r"\u018Fsas s\u0259hif\u0259y\u0259 qay\u0131t v\u0259 Wi-Fi il\u0259 dinl")
    end = html.index('"', start)
    hint = "Yuxarıda yaşıl “ESP Wi-Fi ilə görünür” yazısını gözlə. Bu paket yalnız Wi-Fi bağlantısını yoxlayır."
    html = html[:start] + hint + html[end:]
    script = (HERE / "status.js").read_text(encoding="utf-8")
    return html.replace("</body>", "<script>\n" + script + "</script></body>")


def build(target):
    files = {
        "BASLA.cmd": (HERE / "launcher.cmd.in").read_text(encoding="utf-8").replace("\n", "\r\n"),
        "setup.html": setup_page(),
        "wifi.py": (HERE / "wifi.py").read_text(encoding="utf-8"),
        "air.py": (HARDWARE / "air.py").read_text(encoding="utf-8"),
    }
    with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=9) as out:
        for name, text in files.items():
            out.writestr(name, text.encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("HomeSound_WiFi_Test.zip"))
    args = parser.parse_args()
    build(args.out)
    print(args.out.resolve())
