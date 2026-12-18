"""Rebuild the original, pinned W4 USB recorder from an externally supplied image."""
from pathlib import Path
import base64,hashlib,html,os,subprocess,sys
here=Path(__file__).resolve().parent
if len(sys.argv)!=2:raise SystemExit('Expected the path of the original W4 firmware image.')
image=Path(sys.argv[1]).read_bytes()
digest=hashlib.sha256(image).hexdigest()
if digest!='61e7128cce7d5ee6a25920b89573fab010fc1d0c567a637d0310b6f4f675023a':
    raise SystemExit('Incorrect HomeSound8266 image. Stopped before building.')
nm=here.parents[1]/'setup_src'/'node_modules'
esbuild=nm/'.bin'/('esbuild.cmd' if os.name=='nt' else 'esbuild')
bundle=subprocess.check_output([esbuild,'app.js','--bundle','--target=chrome110','--platform=browser','--format=iife','--minify','--legal-comments=inline'],cwd=here,env={**os.environ,'NODE_PATH':str(nm)}).decode()
if bundle.count('__FIRMWARE__')!=1 or '</script' in bundle.lower():raise ValueError('Invalid bundle')
bundle=bundle.replace('__FIRMWARE__',base64.b64encode(image).decode())
licenses=['W4 SHA-256 · '+digest]
for f in ['esptool-js/LICENSE','@noble/hashes/LICENSE','atob-lite/LICENSE.md','pako/LICENSE']:
    licenses.extend([f,(nm/f).read_text(encoding='utf-8')])
doc=(here/'layout.html').read_text(encoding='utf-8').replace('__BUNDLE__',bundle).replace('__LICENSE__',html.escape(chr(10).join(licenses)))
(here/'HomeSound_USB.html').write_text(doc,encoding='utf-8')
