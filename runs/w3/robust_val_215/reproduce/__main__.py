"""Team 13. Validation only, inference from saved checkpoints."""
import argparse, io, csv, hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile
from collections import Counter
from pathlib import Path

TEAM = Path('/data/teams/team13')
ROOT = TEAM / 'homesound_w3_296c877'
D0 = ROOT / 'runs/d0/full-37be1043a54b6109'
SHARED = [TEAM / 'homesound', Path.home() / 'homesound', ROOT]
SEEDS = (17, 42, 2026)
CLASSES = ['other', 'door_knock', 'doorbell', 'alarm', 'baby_cry']
PROBS = ['p_' + name for name in CLASSES]
CONDITIONS = ['clean','snr20','snr10','snr0','noise_only']
NV, NN = 687, 34
REV = '296c87767b54330e6ec95b763c53fb3f7b2b985b'

VERSION = '5class-v1'
KEY = D0.name
D1 = TEAM / 'W3_D1_171/runs/d1' / KEY
CACHE = ROOT / 'data/features/yamnet' / VERSION / KEY
WORK = TEAM / 'W3_noise_171_214'
PACKAGE = Path(sys.argv[0]).resolve()
RULES = {'knock': [0,.70,0,0,0], 'free':[0,.70,0,.80,.75]}
CLASS_MAP = dict(zip(CLASSES,range(5)))
EXPECTED = {'knock':(85.11,20,51,24), 'free':(87.73,18,50,13)}
C0_SHA = '6f8a360c3ab8f152172342aae4c9d8d5f0b2ce19dd75844fb3cda1c6e64622c5'
SCORER_SHA = 'e5eafcd009cc7b5bf242f8c1ed90615973e64c7a782eaa3dc71cdb9e5aff7ad0'
def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def read(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def write(p, rows):
    with p.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def d_folder(s):
    matches = list(D0.glob(f'seed-{s}-*/best.pt'))
    check(len(matches)==1, f'D0 {s} üçün bir best.pt lazımdır. {D0}')
    return matches[0].parent

PINNED = {
    "manifest/data_manifest.csv": "2946fe838c451d7d879ae15fe3e267e7d9219b63f512223bb371102df25d8f07",
    "manifest/noise_manifest.csv": "d55a09c7bdf4dcc842516d997f49c4632bf5263c08a0fdea2b3ba9c26585219f",
    "manifest/robust_val.csv": "eb33e8cbc416fbca77aa47def73d887ee8fde3716bdc2679f918b578dc8d036e",
    "configs/class_map.json": "fb0cf799b6ca199746f40551e744dc46a2621f3419c849e3ec4f75e20ec2decd",
    "src/eval/make_robust_set.py": "78326541fc4db3b9882441b1de37334455f4a1fdf639603b78dfeed6d188506a",
    "src/models/audio_batch.py": "114962a3aaf1363d78b42b6e4a049ed3978bd043d9ddcef7e9560b0da7ee0397",
    "src/models/homesound_dataset.py": "d792afb63b165b8099b7c21d6a2ba5659066afdba1d16e96f791f25bf95cf15f",
    "src/models/train_d0.py": "709c90ba3c899048152db28d27eede8ecd7596e45ea3b05c1989e7919b4a255a",
    "src/models/yamnet_encoder.py": "c6886f06aa7b66bd3076d41fc16d09ae004f06c0a63aff5d85753bc6ea5f1e81",
    "src/models/yamnet_frontend.py": "f000d16191be1c3945808918f72e93bd0d1e8004333e673a399aa61fe96522ae",
    "src/models/mean_mlp.py": "2790f73e245dd9c3a0d78a6a008afa8ff5406ef4513bcc7cec0257dd0452f46f"
}


def resource(name, expected):
    with zipfile.ZipFile(PACKAGE) as z:
        content = z.read(name)
    check(hashlib.sha256(content).hexdigest() == expected, 'Paketdə fayl dəyişib. ' + name)
    return content

def c0_reference(rows):
    data = list(csv.DictReader(io.StringIO(resource('C0_42.csv', C0_SHA).decode('utf-8-sig'))))
    lookup = {r['file_id']:r for r in data}
    check(len(lookup)==len(data)==len(rows) and set(lookup)=={r['file_id'] for r in rows},'C0 ID fərqi')
    values=[]
    for r in rows:
        item=lookup[r['file_id']]
        v=[float(item[k]) for k in PROBS]
        check(item['split']==r['split']=='val' and item['true_id']==r['label_id'] and
              v.index(max(v))==int(item['pred_id']), 'C0 etiketi və ya sinfi fərqlidir')
        values.append(v)
    validate_clean(rows,values,ROOT/'runs/cnn/C0_weighted_seed42/predictions_val.csv')
    return values

def inputs():
    import soundfile as sf
    groups, hashes, missing = [], {}, []
    for name,n,key,kind in [('data',NV,'file_id','wav16k'),('noise',NN,'noise_id','noise16k')]:
        rows = [r for r in read(ROOT / f'manifest/{name}_manifest.csv') if r['split']=='val']
        check(len(rows)==len({r[key] for r in rows})==n, f'{name} val sayı dəyişib')
        paths = []
        for r in rows:
            fn = r[key]+'.wav'
            check(Path(fn).name==fn and r['path']==f'data/processed/{kind}/{fn}', 'Val fayl yolu gözlənilmir')
            path = next((base/r['path'] for base in [ROOT,*SHARED,TEAM] if (base/r['path']).is_file()), None)
            if path is None:
                missing.append(r['path'])
                continue
            info = sf.info(path)
            check(info.samplerate==16000 and info.channels==1 and info.frames>0 and
                  abs(info.duration-float(r['duration_s']))<=.05, 'Format və ya müddət xətası. '+fn)
            sha=digest(path)
            check(not r.get('sha256') or sha==r['sha256'].lower().strip(),'SHA-256 fərqi. '+fn)
            hashes[r[key]]=sha
            paths.append(path)
        print(f'{kind} · val {len(paths)}/{n}', flush=True)
        groups.append((name,rows,paths))
    check(not missing, f'{len(missing)} WAV çatışmır. İlk 3 yol {missing[:3]}')
    return groups,hashes

def load_models():
    import torch
    from torch import nn
    from src.models.mean_mlp import MeanMLP
    val_sha=digest(CACHE/'val.pt')
    models, paths = {}, {}
    for s in SEEDS:
        for family,directory in [('D0',d_folder(s)),('D1',D1/f'seed-{s}')]:
            name=f'{family}_seed{s}'
            path=directory/'best.pt'
            state=torch.load(path,weights_only=True,map_location='cpu')
            cfg=state['config']
            check(cfg['cache']==KEY and cfg['version']==VERSION and cfg['seed']==s,
                  name+' üçün seed və ya cache fərqlidir')
            if family=='D0':
                check(cfg['mode']=='full' and cfg['model']=='MeanMLP' and cfg['class_map']==CLASS_MAP
                      and cfg['commit']==REV, name+' konfiqurasiyası fərqlidir')
                model=MeanMLP()
            else:
                check(cfg['model']=='MeanMaxMLP' and cfg['class_names']==CLASSES and
                      cfg['cache_sha256']['val']==val_sha and cfg['dims']==[2048,256,5],
                      name+' konfiqurasiyası və ya val.pt dəyişib')
                model=nn.Module()
                model.mlp=nn.Sequential(nn.Linear(2048,256),nn.ReLU(),nn.Dropout(.3),nn.Linear(256,5))
            model.load_state_dict(state['model'],strict=True)
            models[name]=model.mlp.eval().requires_grad_(False)
            paths[name]=path
    return models,paths

def classify(rows,clips,models):
    # The saved embeddings have no padding. D0 is a mean over the P real patches.
    import torch
    check(len(rows)==len(clips) and len(rows)>0,'Klip sayı uyğun gəlmir')
    features=[]
    for r,c in zip(rows,clips,strict=True):
        x=c['embeddings']
        check(r['split']==c['split']=='val' and c['file_id']==r['file_id'] and
              c['label_id']==int(r['label_id']) and x.shape==(c['P'],1024) and len(x)>0
              and x.dtype==torch.float32 and torch.isfinite(x).all().item(),
              'Klip uyğun gəlmir. '+r['file_id'])
        features.append(torch.cat([x.mean(0),x.amax(0)]))
    x=torch.stack(features)
    predictions={}
    with torch.inference_mode():
        for name,head in models.items():
            vals=x[:,:1024].contiguous() if name.startswith('D0_') else x
            predictions[name]=torch.cat([head(batch).softmax(1) for batch in vals.split(32)]).tolist()
    return predictions

def combine(predictions):
    import numpy as np
    all_probs=dict(predictions)
    for family in ('D0','D1'):
        arr=np.array([predictions[f'{family}_seed{s}'] for s in SEEDS],dtype='float64')
        check(arr.ndim==3 and arr.shape[2]==5 and np.isfinite(arr).all() and
              (arr>=0).all() and (arr<=1).all() and np.abs(arr.sum(2)-1).max()<1e-5,
              'Ehtimallar uyğun gəlmir. '+family)
        all_probs[family+'_ensemble']=arr.mean(0)
    blend=.1*all_probs['D0_ensemble']+.9*all_probs['D1_ensemble']
    for family in ('D0','D1'):
        key=family+'_ensemble'
        all_probs[key]=all_probs[key].tolist()
    all_probs['blend']=blend.tolist()
    for rule in RULES:
        all_probs[rule]=all_probs['blend']
    return all_probs

def confirm_rules(rows,predictions):
    import numpy as np
    y=np.array([int(r['label_id']) for r in rows])
    check(len(y)==NV and np.bincount(y).tolist()==[542,39,31,21,54],'Val sinifləri dəyişib')
    mix=np.array(combine(predictions)['blend'])
    for name,rule in RULES.items():
        top=mix.argmax(1)
        yp=np.where(mix.max(1)<np.array(rule)[top],0,top)
        cm=np.bincount(5*y+yp,minlength=25).reshape(5,5)
        macro=(2*cm.diagonal()/(cm.sum(0)+cm.sum(1))).mean()
        result=(round(100*float(macro),2),cm[3,3],cm[4,4],cm[0,1:].sum())
        check(result==EXPECTED[name],f'{name} üçün əvvəlki nəticə alınmadı. {result}')
        print(f'{name} · clean Macro-F1 {macro:.2%} · siqnal {cm[3,3]}/21 · ağlama {cm[4,4]}/54 · yanlış {result[-1]}')

def clean_predictions(clean,models,paths):
    import torch
    cache=torch.load(CACHE/'val.pt',map_location='cpu',weights_only=True)
    values=classify(clean,cache,models)
    for name,path in paths.items():
        ref=path.parent/'predictions_val.csv'
        validate_clean(clean,values[name],ref)
        # Use the original probabilities once the checkpoint reproduces the saved CSV.
        lookup={r['file_id']:[float(r[k]) for k in PROBS] for r in read(ref)}
        values[name]=[lookup[r['file_id']] for r in clean]
    print('6/6 model · 687 təmiz klip üzrə saxlanmış proqnozlar təsdiqləndi.')
    confirm_rules(clean,values)
    return values

def preflight():
    import torch, numpy, pandas, soundfile, h5py, tqdm
    from sklearn.metrics import f1_score
    torch.set_num_threads(2)
    check(ROOT.is_dir(),f'W3 qovluğu tapılmadı. {ROOT}')
    for name,sha in PINNED.items():
        check(digest(ROOT/name)==sha,'W3 faylının versiyası fərqlidir. '+name)
    sys.path.insert(0,str(ROOT))
    from src.models.train_d0 import get_embeddings
    meta=json.loads((CACHE/'metadata.json').read_text())
    key='full-'+hashlib.sha256(json.dumps(meta,sort_keys=True).encode()).hexdigest()[:16]
    check(key==KEY and meta['version']==VERSION and meta['mode']=='full' and
          meta['class_map']==CLASS_MAP and not meta['missing'] and not meta['hash_mismatch'],
          'D0 cache məlumatı fərqlidir')
    for field,name in [('weights','checkpoints/yamnet.h5'),('encoder','src/models/yamnet_encoder.py'),
                       ('frontend','src/models/yamnet_frontend.py'),('manifest','manifest/data_manifest.csv')]:
        check(meta[field+'_sha256']==digest(ROOT/name),name+' D0 ilə uyğun deyil')
    robust=read(ROOT/'manifest/robust_val.csv')
    verify(robust)
    resource('score_robust.py',SCORER_SHA)
    c0_reference(robust)
    print('W2 C0 · seed 42 · 2 782 sətir və validation ID-ləri uyğundur.',flush=True)
    groups,hashes=inputs()
    models,paths=load_models()
    clean=[dict(r,condition='clean') for r in groups[0][1]]
    values=clean_predictions(clean,models,paths)
    check(shutil.disk_usage(TEAM).free>1_000_000_000,'Komanda qovluğunda ən az 1 GB boş yer lazımdır')
    return groups,hashes,models,paths,values

def verify(rows):
    ref = read(ROOT/'manifest/robust_val.csv')
    def index(rr):
        check(len(rr)==len({r['file_id'] for r in rr})==NV*4+NN,'ID və ya say fərqi')
        check(Counter(r['condition'] for r in rr)==dict(zip(CONDITIONS,[NV]*4+[NN])),'Şərtlər uyğun deyil')
        check(all(r['split']=='val' and CLASSES[int(r['label_id'])]==r['label'] for r in rr),'Val və ya sinif xətası')
        return {r['file_id']:dict(r,duration_s=round(float(r['duration_s']),6),snr_db=float(r['snr_db'] or -1)) for r in rr}
    check(index(rows)==index(ref),'Yeni qarışıqlar W1-in robust_val.csv faylı ilə uyğun gəlmir')

def generate(stage,groups,out,sha_by_id):
    (stage/'manifest').mkdir()
    (stage/'configs').mkdir()
    shutil.copyfile(ROOT/'configs/class_map.json',stage/'configs/class_map.json')
    hashes = []
    for name,rows,paths in groups:
        write(stage/f'manifest/{name}_manifest.csv',rows)
        for r,p in zip(rows,paths,strict=True):
            check(digest(p)==sha_by_id[r.get('file_id') or r['noise_id']], 'Səs faylı dəyişib. '+p.name)
            hashes.append(dict(file=p.name,sha256=sha_by_id[r.get('file_id') or r['noise_id']]))
            dest = stage/r['path']
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.symlink_to(p.resolve())
    write(out/'input_sha256.csv',hashes)
    subprocess.run([sys.executable,'-B',str(ROOT/'src/eval/make_robust_set.py'),'--split','val'],cwd=stage,check=True)
    manifest = stage/'manifest/robust_val.csv'
    rows = read(manifest)
    verify(rows)
    shutil.copyfile(manifest,out/'robust_val.csv')
    print('W1 val manifesti ilə eyni qarışıqlar təsdiqləndi.',len(rows))
    return rows

def validate_clean(rows,values,reference):
    ref = read(reference)
    clean = {r['file_id']:(int(r['label_id']),v) for r,v in zip(rows,values,strict=True) if r['condition']=='clean'}
    check(len(clean)==len(ref)==NV and set(clean)=={r['file_id'] for r in ref},'Clean ID fərqi')
    for r in ref:
        y,v = clean[r['file_id']]
        check(r['split']=='val' and int(r['true_id'])==y and int(r['pred_id'])==v.index(max(v)) and
              max(abs(float(r[k])-p) for k,p in zip(PROBS,v,strict=True))<0.001,
              'Clean proqnozlar fərqlidir — '+r['file_id'])

def publish(rows, values, name, stage, out, thresholds=(0,0,0,0,0)):
    import math
    folder = out/name
    folder.mkdir()
    pred = []
    for r,v in zip(rows,values,strict=True):
        check(r['split']=='val' and len(v)==5 and all(0<=x<=1 for x in v) and
              math.isclose(sum(v),1,abs_tol=1e-5),'Split və ya ehtimal xətası')
        label = v.index(max(v))
        if v[label]<thresholds[label]:
            label = 0
        pred.append(dict(file_id=r['file_id'],split='val',true_id=int(r['label_id']),
                         pred_id=label,**dict(zip(PROBS,v))))
    file = folder/'predictions_robust_val.csv'
    write(file,pred)
    subprocess.run([sys.executable,'-B',str(stage/'score_robust.py'),
                    '--manifest','manifest/robust_val.csv','--pred',str(file.relative_to(stage))],
                    cwd=stage,check=True,stdout=subprocess.DEVNULL)
    result = read(folder/'robust_val.csv')
    check([r['condition'] for r in result]==CONDITIONS,'Şərtlər tam deyil')
    scores = []
    for item in result:
        cond = item['condition']
        pairs = [(p['true_id'],p['pred_id']) for r,p in zip(rows,pred) if r['condition']==cond]
        check(len(pairs)==int(item['n']),'Proqnoz sayı fərqlidir')
        cm = [[0]*5 for _ in range(5)]
        for a,b in pairs:
            cm[a][b] += 1
        f1 = [2*cm[i][i]/max(1,sum(cm[i])+sum(line[i] for line in cm)) for i in range(5)]
        macro = sum(f1)/5
        if cond!='noise_only':
            check(abs(macro-float(item['macro_f1']))<.000501,'Macro-F1 fərqi')
        check(sum(cm[0][1:]) == int(item['false_alerts']), 'Yanlış bildiriş sayı fərqlidir')
        scores.append(dict(model=name,**item,accuracy=sum(a==b for a,b in pairs)/len(pairs),
                           macro_f1_exact=macro if cond!='noise_only' else '', alarm_hits=cm[3][3], cry_hits=cm[4][4], knock_hits=cm[1][1],bell_hits=cm[2][2]))
    print(name, '· Macro-F1', *(round(r['macro_f1_exact'],4) for r in scores[:-1]),
          '· yalnız fon üzrə yanlış bildiriş',scores[-1]['false_alerts'])
    return scores

def paired(scores):
    by_id={(r['model'],r['condition']):r for r in scores}
    result=[]
    for condition in CONDITIONS:
        line=dict(seed=42,condition=condition)
        for name in ('C0','D0','D1'):
            r=by_id[name+'_seed42',condition]
            line['n']=r['n']
            for field in ('macro_f1_exact','event_recall','false_alerts','fa_per_hour'):
                line[name+'_'+field]=r[field]
            if name!='C0':
                line[name+'_minus_C0_pp']=round(100*(line[name+'_macro_f1_exact']-
                        line['C0_macro_f1_exact']),4) if condition!='noise_only' else ''
        result.append(line)
    return result

def report(rows, raw, paths, stage, out, destination):
    import torch, numpy as np
    check(not destination.exists(),'Nəticə arxivi artıq var. '+str(destination))
    verify(rows)
    (stage/'score_robust.py').write_bytes(resource('score_robust.py',SCORER_SHA))
    scores=[]
    breakdown={}
    predictions={'C0_seed42':c0_reference(rows),**combine(raw)}
    for name,values in predictions.items():
        result=publish(rows,values,name,stage,out,RULES.get(name,[0]*5))
        scores.extend(result)
        breakdown[name]=json.loads((out/name/'robust_val.json').read_text())['noise_only_by_env']
        if name in EXPECTED:
            clean=result[0]
            metrics=(round(100*clean['macro_f1_exact'],2),clean['alarm_hits'],clean['cry_hits'],int(clean['false_alerts']))
            check(metrics==EXPECTED[name],'Təmiz val göstəriciləri uyğun gəlmir. '+name)
        if name=='C0_seed42':
            check([round(m['macro_f1_exact'],3) for m in result[:4]]==[.759,.704,.655,.493] and
                  int(result[-1]['false_alerts'])==7,'C0 nəticələri dəyişib')
    write(out/'summary.csv',scores)
    write(out/'paired_seed42.csv',paired(scores))
    (out/'noise_by_environment.json').write_text(json.dumps(breakdown,indent=2,ensure_ascii=False))
    meta={
        'split':'val','n':len(rows),'seed_for_mixing':42,'conditions':CONDITIONS,
        'C0_source':'b433c36453d1a1d97270b35c0f5b4129efbf743f','C0_seed':42,
        'C0_csv_sha256':C0_SHA,'score_sha256':SCORER_SHA,'W3_revision':REV,'source_sha256':PINNED,
        'job':os.getenv('SLURM_JOB_ID'),'training_jobs':{'D0':171,'D1':214},
        'checkpoint_sha256':{key:digest(p) for key,p in paths.items()},
        'val_sha256':digest(CACHE/'val.pt'),'yamnet_sha256':digest(ROOT/'checkpoints/yamnet.h5'),
        'robust_manifest_sha256':digest(out/'robust_val.csv'),'package_sha256':digest(PACKAGE),
        'numpy':str(np.__version__),'torch':str(torch.__version__),'seeds':list(SEEDS),
        'ensemble':'mean of 3 softmax vectors per family','blend':{'D0':.1,'D1':.9},
        'rules':RULES,'classes':CLASSES,'fitted_on':'clean val only',
        'decision':'if max(blend) < rule[argmax(blend)], emit other, else argmax(blend)',
        'clean':'Original validation scores after checkpoint reproduction to 0.001, identical argmax.',
        'false_alerts':'Other clips classified as any target. Clip counts, not device alert measurements.',
        'paired_seeds':[42],'retraining':False,'test_evaluated':False}
    (out/'protocol.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False))
    files=[p for p in out.iterdir() if p.is_file()]+list(out.glob('*/predictions_robust_val.csv'))
    check(len(files)==18,'Arxiv tərkibini yoxla')
    temp=destination.with_suffix('.part')
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(files):
            z.write(path,path.relative_to(out).as_posix())
    with zipfile.ZipFile(temp) as z:
        check(z.testzip() is None,'Arxiv yoxlaması uğursuzdur.')
    temp.replace(destination)
    print('W3 NOISE BİTDİ ·',destination)

def evaluate(stage,groups,hashes,models,paths,clean,destination):
    import torch
    from src.models.train_d0 import get_embeddings
    out=stage/'results'
    out.mkdir()
    rows=generate(stage,groups,out,hashes)
    noisy=[dict(r,path=str(stage/r['path'])) for r in rows if r['condition']!='clean']
    check(len(noisy)==3*NV+NN and all(r['split']=='val' for r in noisy),'Val seçimi fərqlidir')
    print('YAMNet · 2 095 yeni klip · D0 və D1 üçün eyni embedding istifadə olunur.',flush=True)
    clips=get_embeddings(noisy,stage/'noisy_val.pt',torch.device('cuda'))
    extra=classify(noisy,clips,models)
    del clips
    raw={}
    for name in models:
        table={r['file_id']:v for r,v in zip(groups[0][1],clean[name],strict=True)}
        table.update({r['file_id']:v for r,v in zip(noisy,extra[name],strict=True)})
        check(len(table)==len(rows),'Təkrar ID')
        raw[name]=[table[r['file_id']] for r in rows]
    report(rows,raw,paths,stage,out,destination)

BATCH = """#!/bin/bash
#SBATCH --job-name=W3_NOISE
#SBATCH --gres=gpu:2g.20gb:1
#SBATCH --time=01:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=W3_NOISE-%j.out
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
exec /data/teams/team13/venv/bin/python -B -u W3_Noise_Val.zip --worker
"""

def command(*args):
    p = subprocess.run(args, cwd=WORK, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip()[-1200:])
    return p.stdout.strip()

def submit():
    import fcntl
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "submit.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if (WORK / "W3_Noise_Results.zip").is_file():
            print("Səs-küy sınağı artıq bitib. Nəticələr", WORK / "W3_Noise_Results.zip")
            return
        active = command("squeue", "--me", "--noheader", "--format=%i|%j|%T")
        if any("|W3_NOISE|" in line for line in active.splitlines()):
            print("Səs-küy sınağı artıq növbədədir. İkinci iş göndərilmədi.")
            return
        rec = WORK / "job.txt"
        if rec.exists():
            jid = rec.read_text().strip()
            check(jid.isdigit(), "Slurm nömrəsini yoxla.")
            state = command("sacct", "-X", "-n", "-j", jid, "--format=State%32", "-P").split()
            if not state or state[0].split("+")[0] not in {"FAILED","CANCELLED","TIMEOUT","OUT_OF_MEMORY","NODE_FAIL","PREEMPTED"}:
                print("Əvvəlki W3_NOISE işi", jid, "· Yeni iş göndərilmədi.")
                return
        for filename, value in [("W3_Noise_Val.zip", PACKAGE.read_bytes()), ("noise_val.sh", BATCH.encode())]:
            dest = WORK / filename
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(value)
            check(dest.read_bytes() == value, f"{filename} dəyişib. Əvvəlki fayl qorundu.")
        command("bash", "-n", "noise_val.sh")
        jid = command("sbatch", "--parsable", "noise_val.sh").split(";")[0]
        check(jid.isdigit(), "Slurm iş nömrəsini squeue --me ilə yoxla.")
        rec.write_text(jid + "\n")
        print("W3_NOISE · Job ID", jid, "· 1 GPU · maksimum 60 dəqiqə")

def status():
    path = WORK / "job.txt"
    if not path.exists():
        print("W3_NOISE üçün hələ iş nömrəsi yoxdur.")
        return
    jid = path.read_text().strip()
    check(jid.isdigit(), "İş nömrəsi yanlışdır.")
    print("W3_NOISE · Job ID", jid)
    state = command("squeue", "--me", "--noheader", "--format=%i|%j|%T|%M|%R")
    print(next((line for line in state.splitlines() if line.startswith(jid + "|")), "Aktiv növbədə görünmür."))
    log = WORK / f"W3_NOISE-{jid}.out"
    if log.exists():
        print("\n".join(log.read_text(errors="replace").splitlines()[-17:]))
    if (WORK / "W3_Noise_Results.zip").is_file():
        print("Arxiv", WORK / "W3_Noise_Results.zip")

def main():
    parser=argparse.ArgumentParser(description='HomeSound W3 · D0/D1 · yalnız validation')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true',help='CPU yoxlaması, Slurm işi başlamır')
    mode.add_argument('--submit',action='store_true',help='Yoxlamadan sonra bir Slurm işi göndər')
    mode.add_argument('--status',action='store_true',help='Növbə və son nəticələr')
    mode.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    if args.status:
        status()
        return
    if args.worker:
        import torch
        check(os.getenv('SLURM_JOB_NAME')=='W3_NOISE' and os.getenv('SLURM_JOB_ID') and
              torch.cuda.is_available(),'Yalnız W3_NOISE işi GPU ilə işləyə bilər.')
        print('W3_NOISE ·',torch.cuda.get_device_name(0))
        checked=preflight()
        with tempfile.TemporaryDirectory(prefix='val-',dir=WORK) as folder:
            evaluate(Path(folder),*checked,WORK/'W3_Noise_Results.zip')
        return
    preflight()
    if args.submit:
        submit()
    else:
        print('W3 NOISE HAZIR · CPU yoxlaması keçdi. GPU işi göndərilmədi.')

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,ImportError,RuntimeError,subprocess.CalledProcessError) as exc:
        raise SystemExit('W3 · '+str(exc))
