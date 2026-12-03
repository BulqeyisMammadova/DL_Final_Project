# src/baseline/features.py
# Məqsəd: hər səsdən 40 MFCC çıxarıb ortalama + standart sapma ilə
#         80 rəqəmlik "barmaq izi" yaratmaq (baseline üçün).
#
# İşə salma: python src/baseline/features.py
# Nəticə:    data/processed/mfcc_features.npz

import os
import numpy as np
import pandas as pd
import soundfile as sf
import librosa
from tqdm import tqdm

MANIFEST = "manifest/data_manifest.csv"
OUT = "data/processed/mfcc_features.npz"

SR = 16000
N_MFCC = 40     
N_FFT = 400     
HOP = 160        


def mfcc_80(path):
    audio, sr = sf.read(path, dtype="float32")
    assert sr == SR, f"{path}: {sr} Hz (16000 olmalıdır)"
    if len(audio) < N_FFT:                       # çox qısa səs: sıfırla uzat
        audio = np.pad(audio, (0, N_FFT - len(audio)))
    m = librosa.feature.mfcc(y=audio, sr=SR, n_mfcc=N_MFCC,
                             n_fft=N_FFT, hop_length=HOP)   # forma: (40, parça sayı)
    return np.concatenate([m.mean(axis=1), m.std(axis=1)])  # forma: (80,)


m = pd.read_csv(MANIFEST, dtype={"source_id": str})
ready = m[m["path"].apply(os.path.exists)]
print(f"Hazır səs: {len(ready)} / {len(m)} (qalanı hələ çevrilməyib)")

X = np.stack([mfcc_80(p) for p in tqdm(ready["path"], desc="MFCC")])

np.savez(OUT,
         X=X,
         file_id=ready["file_id"].to_numpy(dtype=str),
         label_id=ready["label_id"].to_numpy(),
         split=ready["split"].to_numpy(dtype=str))

print(f"\nYazıldı: {OUT}")
print("X forması:", X.shape, "<- (səs sayı, 80)")
print(pd.crosstab(ready["label"], ready["split"]))
