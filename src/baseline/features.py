# src/baseline/features.py
# Məqsəd: hər səsdən 40 MFCC çıxarıb ortalama + standart sapma ilə
#         80 rəqəmlik "barmaq izi" yaratmaq (baseline üçün).
#
# İşə salma: python src/baseline/features.py
# Nəticə:    data/processed/mfcc_features.npz   (YALNIZ train + val)
# Test səsləri burada AÇILMIR. Final testdə B0 test xüsusiyyətlərini özü çıxarır:
#   python src/eval/predict_b0.py --manifest manifest/data_manifest.csv ...  (bax: --split)

import os
import numpy as np
import pandas as pd
import soundfile as sf
import librosa
from tqdm import tqdm

MANIFEST = "manifest/data_manifest.csv"
OUT = "data/processed/mfcc_features.npz"

SR = 16000
N_MFCC = 40      # hər parçada 40 ölçü ("zolaq")
N_FFT = 400      # parça uzunluğu: 400 nümunə = 25 ms
HOP = 160        # parçalar arası addım: 160 nümunə = 10 ms


def mfcc_80_from_audio(audio):
    """16 kHz mono səs dalğası -> 80 rəqəm (40 MFCC-nin ortalaması + std)."""
    audio = np.asarray(audio, dtype="float32")
    if len(audio) < N_FFT:                       # çox qısa səs: sıfırla uzat
        audio = np.pad(audio, (0, N_FFT - len(audio)))
    m = librosa.feature.mfcc(y=audio, sr=SR, n_mfcc=N_MFCC,
                             n_fft=N_FFT, hop_length=HOP)   # forma: (40, parça sayı)
    return np.concatenate([m.mean(axis=1), m.std(axis=1)])  # forma: (80,)


def mfcc_80(path):
    audio, sr = sf.read(path, dtype="float32")
    assert sr == SR, f"{path}: {sr} Hz (16000 olmalıdır)"
    return mfcc_80_from_audio(audio)


def main():
    m = pd.read_csv(MANIFEST, dtype={"source_id": str})
    # Test səsləri final qiymətləndirməyə qədər açılmır (W3 audit tövsiyəsi, 15 dek)
    m = m[m["split"].isin(["train", "val"])]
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


# Bu sətir sayəsində fayl "import" olunanda (məs. testlərdə) main() işə düşmür,
# yalnız "python src/baseline/features.py" ilə birbaşa işə salınanda düşür.
if __name__ == "__main__":
    main()
