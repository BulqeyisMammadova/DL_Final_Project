"""Developer parity test for the 1.935 s model window, without any live post-filter.

Run from the repository root with the project dependencies and Node.js 22+.
Pass the verified weights directory and original yamnet.h5 as positional arguments.
No network, real microphone, training data or held-out test set is used.
"""
import argparse
import gzip
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from bf_weights import model_bytes, selected_checkpoints, THRESHOLDS, SHAPES, head_bytes, require

PC = Path(__file__).resolve().parent / 'pc'
NODE = r"""
import fs from 'node:fs';
import {startModel} from './weights.js';
import {createModel} from './net/model.js';
import {melPatch} from './front.js';
import {decide} from './decision.js';

let net;
await startModel({postMessage({type,data}){
  if(type!=='init')throw Error('Expected init');
  net=createModel(data);
}},fs.readFileSync(process.argv[1]));
const pcm=fs.readFileSync(process.argv[2]);
const x=new Int16Array(pcm.buffer,pcm.byteOffset,pcm.byteLength/2);
const output=[];
for(let base=0;base<x.length;base+=30960){
  const embeddings=[0,7680,15360].map(i=>net.embed(melPatch(x.subarray(base+i,base+i+15600))));
  output.push(decide(Array.from(net.predict(embeddings)),'validation'));
}
console.log(JSON.stringify(output));
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('weights', type=Path)
    parser.add_argument('yamnet', type=Path)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve()))
    import numpy as np
    import soundfile as sf
    import torch
    from src.models.mean_mlp import MeanMLP
    from src.models.yamnet_encoder import YAMNetEncoder
    from src.models.yamnet_frontend import batch_to_patches

    torch.set_num_threads(2)
    packed = model_bytes(args.weights, args.yamnet)
    tests = []
    bell, rate = sf.read(PC / 'doorbell.wav', dtype='int16')
    n = 30960
    require(rate == 16000 and bell.ndim == 1 and len(bell) >= n, 'Invalid sample WAV')
    tests.extend([bell[:n], bell[-n:], np.zeros(n, dtype='int16')])
    rng = np.random.default_rng(243)
    noise = rng.integers(-12000, 12000, size=n, dtype='int16')
    tests.append(noise)
    for gain in [.002, .02, .1, .5]:
        tests.append(np.clip(bell[:n] + gain * noise, -32768, 32767).astype('int16'))
    samples = np.stack(tests).astype('<i2')
    with torch.inference_mode():
        patches, counts = batch_to_patches(torch.tensor(samples, dtype=torch.float32) / 32768, [n] * len(tests))
        require(counts == [3] * len(tests), 'Wrong patch counts')
        x = YAMNetEncoder(args.yamnet)(patches).reshape(len(tests), 3, 1024)
        scores = []
        for seed, blob in selected_checkpoints(args.weights):
            expected = head_bytes(blob, seed)  # Check SHA-256 before loading.
            state = torch.load(io.BytesIO(blob), map_location='cpu', weights_only=True)['model']
            raw = b''.join(state[key].numpy().astype('<f4').tobytes() for key in SHAPES)
            require(raw == expected, f'Incorrect tensor serialization for seed {seed}')
            model = MeanMLP().eval()
            model.load_state_dict(state, strict=True)
            scores.append(model(x, torch.ones(x.shape[:2], dtype=torch.bool)).softmax(-1))
        reference = torch.stack(scores).mean(0).numpy()
    with tempfile.TemporaryDirectory() as folder:
        weights = Path(folder) / 'weights.gz'
        audio = Path(folder) / 'samples.pcm'
        weights.write_bytes(gzip.compress(packed, compresslevel=1))
        audio.write_bytes(samples.tobytes())
        result = json.loads(subprocess.check_output(
            ['node', '--input-type=module', '-e', NODE, str(weights), str(audio)], cwd=PC))
    js = np.array([row['scores'] for row in result])
    np.testing.assert_allclose(js, reference, atol=1e-4, rtol=0)
    winners = reference.argmax(1)
    np.testing.assert_array_equal(js.argmax(1), winners)
    gates = list(THRESHOLDS.values())
    labels = [i if row[i] >= gates[i] else 0 for i, row in zip(winners, reference)]
    np.testing.assert_array_equal([row['label'] for row in result], labels)
    print(f'OK · {len(tests)} windows · max probability delta {np.max(abs(js-reference)):.8g}'
          ' · 3 byte-identical heads · same winners and gated decisions')


if __name__ == '__main__':
    main()
