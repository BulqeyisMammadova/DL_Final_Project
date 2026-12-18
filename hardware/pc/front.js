// HomeSound W3 frontend, matching src/edge/w3.py and YAMNet.
// Google YAMNet, Copyright 2019 The TensorFlow Authors, Apache-2.0.
const FFT = 512, WIN = 400, HOP = 160, FRAMES = 96, BANDS = 64;
const bitrev = new Uint16Array(WIN), win = new Float32Array(WIN);
const cos = new Float64Array(FFT / 2), sin = new Float64Array(FFT / 2);
const round = Math.fround;
for (let i = 0; i < WIN; ++i) {
  let k = 0;
  for (let j = 0; j < 9; ++j) k = (k << 1) | ((i >>> j) & 1);
  bitrev[i] = k;
  // Periodic Hann, including the amplitude scale for signed 16-bit PCM.
  win[i] = (1 - round(Math.cos(round(i * round(2 * Math.PI / WIN))))) / 65536;
}
for (let i = 0; i < FFT / 2; ++i) {
  cos[i] = Math.cos(-2 * Math.PI * i / FFT);
  sin[i] = Math.sin(-2 * Math.PI * i / FFT);
}

// Sparse, unnormalized triangular mel filters. The input is FFT magnitude.
const mel = hz => 1127 * Math.log1p(hz / 700);
const low = mel(125), step = (mel(7500) - low) / (BANDS + 1);
const bank = [];
for (let k = 0; k < BANDS; ++k) {
  const weights = [];
  let start = 0;
  for (let j = 0; j <= FFT / 2; ++j) {
    const weight = 1 - Math.abs((mel(16000 * j / FFT) - low) / step - (k + 1));
    if (weight > 0) {
      if (!weights.length) start = j;
      weights.push(weight);
    }
  }
  bank.push({ start, weights: Float32Array.from(weights) });
}

export function melPatch(pcm) {
  if (!(pcm instanceof Int16Array) || pcm.length !== WIN + HOP * (FRAMES - 1))
    throw new RangeError('W3 üçün 15 600 mono PCM16 nümunəsi lazımdır.');
  const re = new Float64Array(FFT), im = new Float64Array(FFT);
  const mag = new Float32Array(FFT / 2 + 1), out = new Float32Array(FRAMES * BANDS);
  for (let frame = 0; frame < FRAMES; ++frame) {
    re.fill(0);
    im.fill(0);
    const base = frame * HOP;
    for (let i = 0; i < WIN; ++i) re[bitrev[i]] = round(pcm[base + i] * win[i]);
    for (let half = 1; half < FFT; half <<= 1) {
      const size = half << 1, stride = FFT / size;
      for (let i = 0; i < FFT; i += size) {
        for (let j = i, k = 0; j < i + half; ++j, k += stride) {
          const b = j + half, br = re[b], bi = im[b];
          const x = br * cos[k] - bi * sin[k], y = br * sin[k] + bi * cos[k];
          re[b] = re[j] - x;
          im[b] = im[j] - y;
          re[j] += x;
          im[j] += y;
        }
      }
    }
    for (let j = 0; j < mag.length; ++j) mag[j] = Math.sqrt(re[j] * re[j] + im[j] * im[j]);
    for (let k = 0; k < BANDS; ++k) {
      const { start, weights } = bank[k];
      let sum = 0;
      for (let j = 0; j < weights.length; ++j) sum = round(sum + weights[j] * mag[start + j]);
      out[frame * BANDS + k] = Math.log(round(sum + round(0.001)));
    }
  }
  return out;
}
