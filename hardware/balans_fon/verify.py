"""Verify the HomeSound job 243 export and stage only the chosen model and validation evidence.

Run: python3 verify.py NETICE_Modeller.zip output_dir --package BASLA_Telim.zip
Requires NumPy and recent PyTorch. Uses no network and never executes the supplied archives.
"""
import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import re
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import torch

PIN = 'da08750759665492e7fc6291adfd23fd5d512ce80e03383dbf65c4926c036010'
RESULTS_PIN = '8b654c069f4fb6ec3aa05219aab1e0cfc6ca652bc0af88da4f9cd51bcfbb42c4'
SEEDS = (17, 42, 2026)
BASE = 'Balans+Fon'
FINAL = 'Hədlər'
LABELS = ('other', 'door_knock', 'doorbell', 'alarm', 'baby_cry')
FAMILIES = ('Orijinal', 'Balans', 'Fon', BASE)
SPLITS = ('clean', 'snr20', 'snr10', 'snr0', 'noise_only')
MULTIS = [f'{family}_seed{seed}' for family in FAMILIES for seed in SEEDS]
EXPECTED = {
    'SUMMARY.txt', 'protocol.json', 'candidate.json', 'summary.csv', 'comparison.csv',
    'noise_sha256.json', 'mix_plan.csv', 'class_metrics_confusion.csv'
} | {f'{name}/{leaf}' for name in MULTIS + list(FAMILIES) + [FINAL]
     for leaf in ('metrics.csv', 'predictions_robust_val.csv')} | {
    f'{name}/{leaf}' for name in MULTIS[3:] for leaf in ('training.json', 'best.pt')
}
SHAPES = {'mlp.0.weight': (256, 1024), 'mlp.0.bias': (256,),
          'mlp.3.weight': (5, 256), 'mlp.3.bias': (5,)}


def check(valid, message):
    if not valid:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse(data):
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def json_bytes(data):
    return (json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False) + '\n').encode()


def csv_bytes(rows):
    stream = io.StringIO()
    w = csv.DictWriter(stream, list(rows[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return stream.getvalue().encode('utf-8')


def equal(x, y, label):
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        check(math.isclose(x, float(y), abs_tol=1e-11, rel_tol=1e-12), label)
    else:
        check(x == y, label)


def same_rows(expected, data, name):
    rows = parse(data)
    check(len(rows) == len(expected), name + ' count')
    for i,(exp, got) in enumerate(zip(expected, rows)):
        check(exp.keys() == got.keys(), name+' columns')
        for key,v in exp.items():
            equal('' if v is None else v, got[key], f'{name} {i} {key}')


def read_results(archive):
    check(archive.stat().st_size <= 40_000_000, 'Unexpected archive size')
    packed = archive.read_bytes()
    source_hash = sha(packed)
    check(source_hash == RESULTS_PIN, 'Need the unmodified NETICE_Modeller.zip from job 243')
    with zipfile.ZipFile(io.BytesIO(packed)) as z:
        info = z.infolist()
        check(len(info) == len(EXPECTED) and set(z.namelist()) == EXPECTED, 'Unexpected ZIP members')
        check(all(0 < f.file_size <= 2_000_000 for f in info)
              and sum(f.file_size for f in info) <= 30_000_000, 'Oversized ZIP member')
        files = {k: z.read(k) for k in EXPECTED}
    meta = json.loads(files['protocol.json'])
    check(meta['job'] == '243' and meta['package_sha256'] == PIN, 'Wrong package or job')
    check(meta['test_used'] is False and meta['live_app_changed'] is False and
          meta['validation_rows'] == 2782 and meta['training_clips'] == 3842, 'Wrong split')
    check(meta['outputs'] == {k:sha(v) for k,v in files.items() if k != 'protocol.json'},
          'Protocol output hashes')
    return files, meta, source_hash


def inputs(package, meta, files):
    check(package.stat().st_size<2_000_000, 'Unexpected training package size')
    packed=package.read_bytes()
    check(sha(packed)==PIN, 'Need the unmodified BASLA_Telim.zip for job 243')
    with zipfile.ZipFile(io.BytesIO(packed)) as z:
        cfg=json.loads(z.read('payload/config.json'))
        pins=json.loads(z.read('payload/checks.json'))
        check(meta['config']==cfg and meta['inputs']==pins, 'Training configuration or source pins')
        for name, h in pins['files'].items():
            check(sha(z.read('payload/'+name))==h, name+' hash')
        clips=parse(z.read('payload/manifest/clips.csv'))
        noises=parse(z.read('payload/manifest/backgrounds.csv'))
        rows=parse(z.read('payload/manifest/robust_val.csv'))
        reference=parse(z.read('payload/reference.csv'))
    train=[r for r in clips if r['split']=='train']
    bg={r['noise_id']:r for r in noises}
    nh=json.loads(files['noise_sha256.json'])
    check(set(nh)==set(bg) and all(re.fullmatch('[0-9a-f]{64}', s) for s in nh.values()),'Noise IDs')
    mix=parse(files['mix_plan.csv'])
    check([r['file_id'] for r in mix]==[r['file_id'] for r in train] and
          Counter(r['mode'] for r in mix)==meta['train_mixes'], 'Augmentation rows')
    for r in mix:
        check(r['split']=='train', 'Wrong training split')
        if r['mode']=='silent_original':
            check(not r['noise_id'], 'Unmixed clip')
        else:
            n=bg[r['noise_id']]
            check(r['mode']=='mix' and n['split']=='train' and n['environment']==r['environment']
                  and int(r['snr_db']) in (20,10,0), 'Noise mismatch')
    check(Counter(r['condition'] for r in rows)==dict(zip(SPLITS,[687]*4+[34]))
          and all(r['split']=='val' for r in rows), 'Validation conditions')
    counts=np.bincount([int(r['label_id']) for r in train])
    return cfg,rows,reference,counts


def read_predictions(records, rows, name):
    check(len(records)==len(rows) and all(p['file_id']==r['file_id'] and
          p['split']=='val' and p['true_id']==r['label_id'] for p,r in zip(records,rows)),name+' IDs')
    probs=np.array([[float(p['p_'+k]) for k in LABELS] for p in records], dtype=np.float64)
    check(np.isfinite(probs).all() and ((0<=probs)&(probs<=1)).all() and
          np.allclose(probs.sum(axis=1),1,atol=1e-6,rtol=0),name+' probabilities')
    return probs, np.array([int(p['pred_id']) for p in records])


def summarize(name, y, yp, cond, seconds):
    results=[]
    classes=[]
    for c in SPLITS:
        idx=cond==c
        matrix=np.bincount(y[idx]*5+yp[idx], minlength=25).reshape(5,5)
        support=matrix.sum(axis=1)
        predicted=matrix.sum(axis=0)
        tp=matrix.diagonal()
        f1=2*tp/np.maximum(1,support+predicted)
        fa=int(matrix[0,1:].sum())
        hours=float(seconds[idx & (y==0)].sum()/3600)
        hits=int(tp[1:].sum())
        events=int(support[1:].sum())
        n=int(matrix.sum())
        results.append(dict(model=name,condition=c,n=n,accuracy=float(tp.sum()/n),
            macro_f1=float(f1.mean()) if events else None,event_recall=hits/events if events else None,
            correct_events=hits,events=events,false_alerts=fa,background_hours=hours,fa_per_hour=fa/hours))
        for i,k in enumerate(LABELS):
            classes.append(dict(model=name,condition=c,label=k,support=int(support[i]),predicted=int(predicted[i]),
                precision=float(tp[i]/predicted[i]) if predicted[i] else None,
                recall=float(tp[i]/support[i]) if support[i] else None,
                f1=float(f1[i]) if support[i]+predicted[i] else None,
                **{'pred_'+label:int(v) for label,v in zip(LABELS,matrix[i])}))
    return results,classes


def tune(y,p,seconds,grid):
    pred=p.argmax(1)
    true_count=np.bincount(y,minlength=5).tolist()
    hours=sum(float(s) for s in seconds[y==0])/3600
    target=sum(true_count[1:])
    minimum=min(math.ceil(.85*target),int(((pred==y)&(y>0)).sum()))
    options=[]
    for i in range(1,5):
        choices={}
        for t in grid:
            keep=(pred==i)&(p[:,i]>=t)
            counts=(int(keep.sum()),int((keep&(y==i)).sum()),int((keep&(y==0)).sum()))
            choices.setdefault(counts,t)
        options.append([(n,h,fa,2*h/(n+true_count[i]),t) for (n,h,fa),t in choices.items()])
    best=None
    seen=good=0
    for combo in itertools.product(*options):
        hits=sum(a[1] for a in combo)
        if hits<minimum:
            continue
        seen+=1
        fa=sum(a[2] for a in combo)
        meets=hits>=math.ceil(.85*target) and fa/hours<=2
        good+=int(meets)
        macro=(2*(true_count[0]-fa)/(true_count[0]+len(y)-sum(a[0] for a in combo))
               +sum(a[3] for a in combo))/5
        rank=(meets,macro,-fa,hits,tuple(-a[4] for a in combo))
        if best is None or rank>best:
            best=rank
    check(best is not None,'Threshold grid failure')
    cuts=[0.0]+[-x for x in best[4]]
    return dict(thresholds=dict(zip(LABELS,cuts)),both_targets_met=best[0],macro_f1=best[1],
                event_recall=best[3]/target,false_alerts=-best[2],fa_per_hour=-best[2]/hours,
                full_goal_states=good,recall_floor_states=seen,minimum_hits=minimum,events=target)


def weights(files, counts, cfg):
    out={}
    for seed,epoch in zip(SEEDS,(15,11,20)):
        key=f'{BASE}_seed{seed}'
        path=key+'/best.pt'
        blob=files[path]
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            check(4<=len(z.infolist())<32 and sum(f.file_size for f in z.infolist())<2_000_000
                  and all(f.compress_type==zipfile.ZIP_STORED for f in z.infolist()),
                  'Unexpected checkpoint layout')
        state=torch.load(io.BytesIO(blob),map_location='cpu',weights_only=True)
        check(set(state)=={'model','config','epoch','macro_f1'}, 'Checkpoint fields')
        history=json.loads(files[key+'/training.json'])
        c=state['config']
        check(history['config']==c and state['epoch']==epoch==history['best_epoch'] and
              max(history['history'],key=lambda r:r['clean_val_macro_f1'])['epoch']==epoch,
              key+' training history')
        equal(state['macro_f1'],history['history'][epoch-1]['clean_val_macro_f1'],key+' F1')
        check(c['seed']==seed and c['variant']==BASE and c['pooling']=='mean' and
              c['encoder']=='frozen YAMNet' and c['model']=='MeanMLP' and c['noise'] is True
              and c['power']==.5 and c['class_map']==dict(zip(LABELS,range(5)))
              and all(c[k]==cfg[k] for k in ('batch_size','epochs','patience','lr')) and
              np.allclose(c['class_weights'],(counts.sum()/(5*counts))**.5),key+' config')
        tensors=state['model']
        check(set(tensors)==set(SHAPES),key+' layer names')
        for k,shape in SHAPES.items():
            x=tensors[k]
            check(type(x) is torch.Tensor and x.dtype==torch.float32 and x.device.type=='cpu'
                  and tuple(x.shape)==shape and x.is_contiguous() and bool(torch.isfinite(x).all()),key+' '+k)
        out[f'weights/BalansFon_seed{seed}.pt']=blob
    return out


def verify(archive, package):
    files,meta,source_hash=read_results(Path(archive))
    config,rows,reference,counts=inputs(Path(package),meta,files)
    y=np.array([int(r['label_id']) for r in rows])
    cond=np.array([r['condition'] for r in rows])
    seconds=np.array([float(r['duration_s']) for r in rows])
    policy=config['validation_selection']
    prior=read_predictions(reference,rows,'reference')[0]
    all_scores=[]
    all_classes=[]
    comparison=[]
    ranking={}
    raw={}
    for family in FAMILIES+(FINAL,):
        if family==FINAL:
            check(max(ranking,key=ranking.get)==BASE,'Wrong winner')
            clean=cond=='clean'
            fit=tune(y[clean],raw[BASE][clean],seconds[clean],policy['grid'])
            cuts=list(fit['thresholds'].values())
            check(cuts==[0,.5,.6,.85,0],'Unexpected thresholds for job 243')
            order=[FINAL]
        else:
            cuts=[0.0]*5
            order=[f'{family}_seed{s}' for s in SEEDS]+[family]
        seeds=[]
        for name in order:
            p,saved=read_predictions(parse(files[name+'/predictions_robust_val.csv']),rows,name)
            if name!=family:
                seeds.append(p)
            else:
                expected=raw[BASE] if family==FINAL else np.mean(seeds,axis=0,dtype=np.float64)
                check(np.allclose(p,expected,atol=1e-13,rtol=0),name+' ensemble')
                raw[name]=p
            winner=p.argmax(1)
            yp=np.where(p.max(1)>=np.array(cuts)[winner],winner,0)
            check(np.array_equal(yp,saved),name+' selected labels')
            stats,classes=summarize(name,y,yp,cond,seconds)
            same_rows(stats,files[name+'/metrics.csv'],name)
            all_scores+=stats
            all_classes+=classes
        clean_stat=stats[0]
        mean=float(np.mean([s['macro_f1'] for s in stats[:4]]))
        ranking[family]=(mean,clean_stat['macro_f1'],-clean_stat['false_alerts'])
        comparison.append(dict(model=family,mean_macro_f1=mean,clean_accuracy=clean_stat['accuracy'],
            clean_macro_f1=clean_stat['macro_f1'],clean_recall=clean_stat['event_recall'],
            clean_false_alerts=clean_stat['false_alerts'],clean_fa_per_hour=clean_stat['fa_per_hour'],
            noise_only_false_alerts=stats[-1]['false_alerts'],
            **{s['condition']+'_recall':s['event_recall'] for s in stats[1:4]}))
    same_rows(all_scores,files['summary.csv'],'summary')
    same_rows(all_classes,files['class_metrics_confusion.csv'],'confusion')
    same_rows(comparison,files['comparison.csv'],'comparison')
    drift=dict(max_probability_delta=float(np.abs(raw['Orijinal']-prior).max()),
               argmax_differences=int((raw['Orijinal'].argmax(1)!=prior.argmax(1)).sum()))
    check(drift['argmax_differences']==0 and drift['max_probability_delta']<=.003,'D0 drift')
    candidate=json.loads(files['candidate.json'])
    checkpoints=[dict(seed=s,checkpoint=f'{BASE}_seed{s}/best.pt',sha256=sha(files[f'{BASE}_seed{s}/best.pt'])) for s in SEEDS]
    check(candidate['base']==BASE and candidate['model']==FINAL and candidate['seeds']==checkpoints
          and candidate['classes']==list(LABELS) and candidate['policy']==policy
          and candidate['encoder']=='frozen YAMNet, 16 kHz mono' and candidate['pooling']=='mean per unpadded clip'
          and candidate['decision']==policy['decision'] and candidate['original_D0_reproduction']==drift
          and candidate['live_app_changed'] is False,'Candidate metadata')
    for k,x in fit.items():
        equal(x,candidate['calibration'][k],k)
    check([round(comparison[-1][k]*100,2) for k in ['mean_macro_f1','clean_macro_f1','clean_accuracy','clean_recall']]
          ==[78.28,87.28,94.32,82.76] and comparison[-1]['clean_false_alerts']==14,'Job 243 summary')
    output=weights(files,counts,config)
    for item in checkpoints:
        item['checkpoint']=f"../weights/BalansFon_seed{item['seed']}.pt"
    output['report/candidate.json']=json_bytes(dict(model=FINAL,base=BASE,seeds=checkpoints,
        classes=list(LABELS),encoder='frozen YAMNet, 16 kHz mono',pooling='mean per unpadded clip',
        decision=policy['decision'],policy=policy,calibration=fit,original_D0_reproduction=drift,
        scope='Validation candidate from job 243. Live notification filters are separate.'))
    output['report/comparison.csv']=csv_bytes(comparison)
    output['report/metrics.csv']=csv_bytes([r for r in all_scores if r['model'] in (BASE,FINAL) or r['model'].startswith(BASE+'_')])
    output['report/per_class.csv']=csv_bytes([r for r in all_classes if r['model'] in (BASE,FINAL)])
    output['report/provenance.json']=json_bytes(dict(job=243,split='val',test_used=False,
        results_sha256=source_hash,training_package_sha256=PIN,validation_rows=len(rows),training_clips=3842,
        yamnet_sha256=config['weights']['yamnet'],source_sha256=config['w1_revision_sha256'],
        hyperparameters={k:config[k] for k in ('epochs','lr','patience','batch_size','training_recipe','noise',
                                              'train_mixing_seed','validation_mixing_seed')},
        selected_variant=config['variants'][BASE],
        hashes={k:sha(files[k]) for k in ('protocol.json','candidate.json','mix_plan.csv','noise_sha256.json',
                                         *[n+'/predictions_robust_val.csv' for n in MULTIS+list(FAMILIES)+[FINAL]])},
        artifacts={k:sha(data) for k,data in output.items()},
        audit='Recomputed from saved probabilities. No independent test, new inference or device measurement.'))
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--package',type=Path,default=Path('BASLA_Telim.zip'))
    args=parser.parse_args()
    torch.set_num_threads(1)
    check(not args.output.exists(),'Use a new output directory')
    files=verify(args.archive,args.package)
    args.output.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        stage=Path(tmp)/'verified'
        for rel,data in files.items():
            path=stage/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        stage.rename(args.output)
    print('Job 243 validation verified. Exported',len(files),'files under',args.output)

if __name__=='__main__':
    main()
