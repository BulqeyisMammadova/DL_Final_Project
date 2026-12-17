"""Developer only. Bundle a W3 Lite dashboard from seven locally supplied, hash-checked model files."""
import base64,gzip,hashlib,html,json,os,re,sys,subprocess
from pathlib import Path
import numpy as np
if len(sys.argv)!=2:raise SystemExit('python build_app.py <W3 weights folder>')
weights=Path(sys.argv[1]).resolve()
os.chdir(Path(__file__).resolve().parent)
def text(p):return Path(p).read_text(encoding='utf-8')
def b64(data):return base64.b64encode(data).decode()
def sha(data):return hashlib.sha256(data).hexdigest()
manifest=json.loads(text('pc/net/manifest.js').split('export default ',1)[1].strip().rstrip(';'))
data=bytearray()
for f in manifest['files']:
    block=(weights/f['name']).read_bytes()
    if sha(block)!=f['sha256']:raise ValueError('Wrong file: '+f['name'])
    for start,size in f['regions']:data.extend(block[start:start+size])
if sha(data)!=manifest['sha256']:raise ValueError('Inconsistent model')
x=np.frombuffer(data,'<f4')
step=np.exp2(np.maximum(-14,np.frexp(x)[1].astype(np.int32)-1)-8)
arr=(np.rint(x/step)*step).astype('<f2')
v=arr.view('<u2')
if (v%4).any() or not np.isfinite(arr).all():raise ValueError('Invalid coefficient')
high=gzip.compress((v>>8).astype('u1').tobytes(),compresslevel=6,mtime=0)
low=np.packbits(np.unpackbits(v.astype('u1')[:,None],axis=-1,bitorder='little')[:,2:],bitorder='little').tobytes()
exe=Path('setup_src/node_modules/.bin')/('esbuild.cmd' if os.name=='nt' else 'esbuild')
def bundle(src):
    return subprocess.check_output([exe,'--minify','--target=chrome110','--bundle','--format=iife','--legal-comments=inline','--platform=browser','--resolve-extensions=.js,.json'],
                           input=src.encode()).decode()
# Keep relative imports in the same directory as their sources.
exe=exe.absolute()
os.chdir('pc')
source=re.sub('const n=[0-9]+,cut=[0-9]+;',f'const n={len(x)},cut={len(high)};',text('app.js'))
worker=bundle(text('worker.js')).replace('__MODELSHA__',sha(arr.astype('<f4').tobytes()))
app=bundle(source)
if '</script' in (worker+app).lower():raise ValueError('Unexpected tag')
out=text('index.html').replace('__DOORBELL__',b64(Path('doorbell.wav').read_bytes())).replace('__LICENSE__',html.escape(text('YAMNET-LICENSE.txt'))).replace('__WORKER__',worker).replace('__WEIGHTS__',b64(high+low)).replace('__APP__',app)
Path('app.html').write_bytes(out.encode())
print('HomeSound Wi-Fi · W3 Lite',sha(out.encode()))
