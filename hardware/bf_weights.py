"""Pack Team 13 D0 checkpoints and the frozen YAMNet encoder without deserializing pickle."""
from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path

SEEDS = (17, 42, 2026)
# Original checkpoint digests from job 243, not taken on trust from user input.
HEAD_SHA = {
    17:   '90da5af8cffc6127bf4b236dbe48c2afb7d22ec47daf9c37e53776aa39ac036c',
    42:   'ab27c186764824ac361a1ff7bec7012d29642023625d4a186171d8c9b01c8201',
    2026: '7ad08210f81faf0f580c26ec40090dd8c4cc6932886db573b8f73416d04dad77',
}
MODEL_SHA = '4da8993943a3522102d8f86d3ab700cec00e63d41b0ee15ea88adfe328ce3e19'
CLASSES = ['other', 'door_knock', 'doorbell', 'alarm', 'baby_cry']
THRESHOLDS = dict(zip(CLASSES, [0., .50, .60, .85, 0.]))
SHAPES = {'mlp.0.weight': (256, 1024), 'mlp.0.bias': (256,),
          'mlp.3.weight': (5, 256), 'mlp.3.bias': (5,)}
YAMNET_SHA = '13c3308955bbfaef262f175ac9c40e47b134573a93984f009220dd7cc12a1744'
ENCODER_SHA = 'e121ba1358183d97c38eeab71a5f929e19450fc9c0cbe250b9ad502166f700e6'
# Original Keras HDF5 file layout, one (offset, byte count) per tensor.
# The pinned SHA prevents applying these offsets to a different HDF5 layout.
REGIONS = (
    (14928, 1152), (16080, 128), (16208, 128), (16336, 128),
    (27512, 1152), (16464, 128), (16592, 128), (16720, 128),
    (39088, 8192), (28664, 256), (28920, 256), (29176, 256),
    (57848, 2304), (64792, 256), (65048, 256), (65304, 256),
    (71728, 32768), (65560, 512), (66072, 512), (109680, 512),
    (117208, 4608), (110192, 512), (110704, 512), (111216, 512),
    (131344, 65536), (201520, 512), (202032, 512), (202544, 512),
    (209496, 4608), (203056, 512), (219016, 512), (219528, 512),
    (225680, 131072), (220040, 1024), (361664, 1024), (362688, 1024),
    (369696, 9216), (383552, 1024), (384576, 1024), (387648, 1024),
    (392544, 262144), (388672, 1024), (659600, 1024), (660624, 1024),
    (667304, 9216), (681160, 1024), (682184, 1024), (685256, 1024),
    (690152, 524288), (1219080, 2048), (1223176, 2048), (1225224, 2048),
    (1231160, 18432), (1254232, 2048), (1258328, 2048), (1260376, 2048),
    (1265272, 1048576), (2318488, 2048), (2322584, 2048), (2324632, 2048),
    (2330568, 18432), (2353640, 2048), (2357736, 2048), (2359784, 2048),
    (2364680, 1048576), (3417896, 2048), (3421992, 2048), (3424040, 2048),
    (3429984, 18432), (3453064, 2048), (3457160, 2048), (3459208, 2048),
    (3464104, 1048576), (4517328, 2048), (4521424, 2048), (4523472, 2048),
    (4529416, 18432), (4552496, 2048), (4556592, 2048), (4558640, 2048),
    (4563536, 1048576), (5616760, 2048), (5620856, 2048), (5622904, 2048),
    (5628848, 18432), (5651928, 2048), (5656024, 2048), (5658072, 2048),
    (5662968, 1048576), (6716192, 2048), (6720288, 2048), (6722336, 2048),
    (6728280, 18432), (6751360, 2048), (6755456, 2048), (6757504, 2048),
    (6762400, 2097152), (8864200, 4096), (8870344, 4096), (8874440, 4096),
    (8882760, 36864), (8924272, 4096), (8930416, 4096), (8934512, 4096),
    (8941456, 4194304), (13140408, 4096), (13146552, 4096), (13150648, 4096),
)
MODEL_SIZE = 16033596
PACKAGE_SHA = 'da08750759665492e7fc6291adfd23fd5d512ce80e03383dbf65c4926c036010'
MAX_PT = 2 * 1024**2


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def block(archive, name, limit):
    info = archive.getinfo(name)
    require(0 < info.file_size <= limit, 'Fayl ölçüsü uyğun deyil: ' + name)
    return archive.read(info)


def check_archive(z):
    names = z.namelist()
    require(0 < len(names) == len(set(names)) <= 300, 'Arxivdə təkrar ad və ya çox sayda fayl var.')


def encoder_bytes(yamnet):
    path = Path(yamnet)
    require(path.stat().st_size <= 16 * 1024**2, 'YAMNet ölçüsü uyğun deyil.')
    data = path.read_bytes()
    if sha(data) == ENCODER_SHA:  # original packed float32 regions, e.g. for the Windows installer
        return data
    require(sha(data) == YAMNET_SHA, 'YAMNet çəkilərinin SHA-256 dəyəri fərqlidir.')
    result = b''.join(data[start:start+size] for start, size in REGIONS)
    require(sha(result) == ENCODER_SHA, 'YAMNet modelinin çevrilməsi alınmadı.')
    return result


def head_bytes(blob, seed):
    """Read only the checked float storage regions in the Torch ZIP."""
    require(0 < len(blob) <= MAX_PT, 'Çəki faylının ölçüsü uyğun deyil.')
    require(sha(blob) == HEAD_SHA[seed], f'243-cü işin seed {seed} çəkisi fərqlidir.')
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        check_archive(z)
        prefix, = [n[:-len('data.pkl')] for n in z.namelist() if n.endswith('/data.pkl')]
        require(block(z,prefix+'byteorder',8) == b'little', 'Little endian tələb olunur.')
        tensors=[]
        for idx,shape in enumerate(SHAPES.values()):
            size=math.prod(shape)*4
            raw=block(z,prefix+'data/'+str(idx),size)
            require(len(raw)==size,
                    'Model əmsalları uyğun deyil.')
            tensors.append(raw)
    return b''.join(tensors)


def check_candidate(doc):
    require(doc['base']=='Balans+Fon' and doc['model']=='Hədlər' and doc['classes']==CLASSES
            and doc['calibration']['thresholds']==THRESHOLDS and doc.get('live_app_changed',False) is False
            and [item['seed'] for item in doc['seeds']]==list(SEEDS),
            'Yalnız 243-cü işin Balans+Fon modeli və onun hədləri dəstəklənir.')


def selected_checkpoints(results):
    """Validate the result ZIP from the server, or previously verified exported files."""
    path=Path(results)
    if path.is_dir():
        # The reviewed export keeps the job candidate and weights in sibling directories.
        if (path/'weights').is_dir():
            path=path/'weights'
        report=path.parent/'report'/'candidate.json'
        if report.is_file():
            doc=json.loads(report.read_bytes())
            check_candidate(doc)
            require([item['sha256'] for item in doc['seeds']]==list(HEAD_SHA.values()),
                    'Hesabatdakı çəki imzaları fərqlidir.')
        for seed in SEEDS:
            f=path/f'BalansFon_seed{seed}.pt'
            require(f.stat().st_size<=MAX_PT,'Model ölçüsü uyğun deyil.')
            blob=f.read_bytes()
            require(sha(blob)==HEAD_SHA[seed], 'Çəki fərqlidir: '+f.name)
            yield seed,blob
        return
    require(path.stat().st_size <= 64 * 1024**2, 'NETICE_Modeller.zip ölçüsü uyğun deyil.')
    with zipfile.ZipFile(path) as z:
        check_archive(z)
        meta=json.loads(block(z,'protocol.json',256*1024))
        require(str(meta['job'])=='243' and meta['package_sha256']==PACKAGE_SHA
                and meta['training_clips']==3842 and meta['validation_rows']==2782
                and meta['test_used'] is False and meta['config']['weights']['yamnet']==YAMNET_SHA,
                'NETICE_Modeller.zip 243-cü təlimdən olmalıdır.')
        doc_raw=block(z,'candidate.json',32768)
        require(sha(doc_raw)==meta['outputs']['candidate.json'],'candidate.json SHA-256 fərqlidir.')
        doc=json.loads(doc_raw)
        check_candidate(doc)
        for item in doc['seeds']:
            seed=item['seed']
            name=f'Balans+Fon_seed{seed}/best.pt'
            blob=block(z,name,MAX_PT)
            require(item['checkpoint']==name and sha(blob)==item['sha256']==meta['outputs'][name],
                    'Çəki fərqlidir: '+name)
            yield seed,blob


def model_bytes(results, yamnet):
    encoder=encoder_bytes(yamnet)
    heads=[head_bytes(blob,seed) for seed,blob in selected_checkpoints(results)]
    model=encoder+b''.join(heads)
    require(len(model)==MODEL_SIZE and sha(model)==MODEL_SHA, 'Model bütövlüyü yoxlanmadı.')
    return model


def inject_weights(template_html, blob):
    require(len(blob)==MODEL_SIZE and sha(blob)==MODEL_SHA, 'Model bütövlüyü yoxlanmadı.')
    for tag in ('__WEIGHTS__','__MODELSHA__'):
        require(template_html.count(tag)==1, 'Şablonda işarə çatışmır: '+tag)
    encoded=base64.b64encode(gzip.compress(blob,compresslevel=5,mtime=0)).decode('ascii')
    return template_html.replace('__MODELSHA__',sha(blob)).replace('__WEIGHTS__',encoded)
