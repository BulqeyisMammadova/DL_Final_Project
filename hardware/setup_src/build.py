"""Build the standalone provisioning page, embedding the firmware and binding its checksum."""
from pathlib import Path
import base64,hashlib,html,subprocess,sys,os
here=Path(__file__).resolve().parent
fw=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else here.parent/'firmware'/'HomeSoundWiFi'/'HomeSoundWiFi.ino.bin'
# Fixture-only mode never touches the output shipped to the user.
outpath=here/'qa_setup.html' if '--test' in sys.argv else here.parent/'pc'/'setup.html'
os.chdir(here)
data=fw.read_bytes()
assert data[0]==233 and 220000<len(data)<900000
if '--test' not in sys.argv:assert b'HS_W5' in data and b'HS_SAVED' in data
sha=hashlib.sha256(data).hexdigest()
nm=here/'node_modules'
if not nm.exists():raise SystemExit('Run npm ci in setup_src first.')
env={**os.environ,'NODE_PATH':str(nm)}
js=subprocess.check_output([nm/'.bin'/('esbuild.cmd' if os.name=='nt' else 'esbuild'),'app.js','--bundle','--target=chrome110','--platform=browser','--format=iife','--minify','--legal-comments=inline',f'--define:__IMAGE_SIZE__={len(data)}'],env=env).decode()
assert js.count('__FIRMWARE__')==1 and '__IMAGE_SHA__' in js
js=js.replace('__FIRMWARE__',base64.b64encode(data).decode()).replace('__IMAGE_SHA__',sha)
assert '</script' not in js.lower()
lic='Wi-Fi SHA-256 · '+sha+'\n'
for f in ['esptool-js/LICENSE','@noble/hashes/LICENSE','atob-lite/LICENSE.md','pako/LICENSE']:
    lic+='\n'+f+'\n'+(nm/f).read_text(encoding='utf-8')+'\n'
out=Path('layout.html').read_text(encoding='utf-8').replace('__BUNDLE__',js).replace('__LICENSE__',html.escape(lic))
assert not any(k in out for k in ('fixturePort','fixturePCM','mockSerial','__FIRMWARE__','__BUNDLE__','__IMAGE_SIZE__','__IMAGE_SHA__'))
outpath.parent.mkdir(parents=True,exist_ok=True)
outpath.write_text(out,encoding="utf-8")
print(outpath.name, outpath.stat().st_size, 'firmware',len(data), sha)
