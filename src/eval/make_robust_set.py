# src/eval/make_robust_set.py
# Məqsəd: "evə yaxın" test dəsti yaratmaq (ev yazıları olmadığı üçün).
#   1) Səs-küylü test: hər val/test klipinə noise paketindən səs qatırıq
#      (fan / street / kitchen / tv_speech) — SNR 20, 10, 0 dB.
#   2) Fon (noise_only): noise paketinin həmin split-dəki klipləri, tək başına.
#      Burada heç bir hədəf səs yoxdur -> model bildiriş verərsə, yanlış bildirişdir.
#
# Vacib:
#   - val klipləri yalnız val noise ilə, test klipləri yalnız test noise ilə qarışır
#     (noise train hissəsi augmentation üçün istifadə oluna bilər -> leakage olmasın).
#   - Hər şey seed ilə sabitdir: kim işlətsə, EYNİ faylları alır.
#     Ona görə səs fayllarını göndərməyə ehtiyac yoxdur — hər kəs özündə yaradır.
#
# İşə salma:
#   python src/eval/make_robust_set.py --split val      # inkişaf üçün
#   python src/eval/make_robust_set.py --split test     # YALNIZ final qiymətləndirmədə
#     (test-də docs/data_audit/noise_excluded_from_test.csv-dəki 30 fon klipi avtomatik çıxarılır)
# Nəticə:
#   data/processed/robust/<split>/snr<X>/<file_id>.wav   (git-ə getmir)
#   manifest/robust_<split>.csv                          (hansı fayl, hansı səs-küy, hansı SNR)

import os
import zlib
import argparse
import numpy as np
import pandas as pd
import soundfile as sf
from tqdm import tqdm

SEED = 42
SR = 16000
SNRS = [20, 10, 0]          # dB: 20 = zəif fon, 10 = orta, 0 = səs-küy siqnal qədər güclü
MANIFEST = "manifest/data_manifest.csv"
NOISE_MANIFEST = "manifest/noise_manifest.csv"
# Test-də istifadə OLUNMAYAN fon klipləri: 15 dek split düzəlişindən əvvəl val-da idi və
# threshold tənzimlənməsində istifadə olunub (W2-nin tapıntısı). Yalnız --split test-ə aiddir.
EXCLUDE_FROM_TEST = "docs/data_audit/noise_excluded_from_test.csv"


def rms(x):
    return float(np.sqrt(np.mean(np.square(x), dtype="float64")))


def mix_at_snr(signal, noise, snr_db, rng):
    """signal-a noise-u verilən SNR-də qatır. Noise qısadırsa təkrarlanır."""
    n = len(signal)
    if len(noise) < n:                                   # qısa noise -> təkrarla
        noise = np.tile(noise, int(np.ceil(n / len(noise))))
    start = rng.integers(0, len(noise) - n + 1)          # təsadüfi yerdən kəs
    noise = noise[start:start + n]

    s, z = rms(signal), rms(noise)
    if s < 1e-8 or z < 1e-8:                             # səssiz klip -> dəyişmə
        return signal.astype("float32")
    # SNR = 20*log10(s / (k*z))  ->  k = s / (z * 10^(SNR/20))
    k = s / (z * 10 ** (snr_db / 20))
    mix = signal + k * noise
    peak = np.abs(mix).max()
    if peak > 0.99:                                      # "clipping" olmasın
        mix = mix * (0.99 / peak)
    return mix.astype("float32")


def load(path):
    audio, sr = sf.read(path, dtype="float32")
    assert sr == SR, f"{path}: {sr} Hz (16000 olmalıdır)"
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return audio


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["val", "test"], default="val")
    args = ap.parse_args()

    m = pd.read_csv(MANIFEST, dtype={"source_id": str})
    nz = pd.read_csv(NOISE_MANIFEST, dtype={"source_id": str})
    clips = m[m["split"] == args.split].reset_index(drop=True)
    noises = nz[nz["split"] == args.split].reset_index(drop=True)
    if args.split == "test":
        excl = set(pd.read_csv(EXCLUDE_FROM_TEST)["noise_id"])
        before = len(noises)
        noises = noises[~noises["noise_id"].isin(excl)].reset_index(drop=True)
        print(f"Tənzimləmədə istifadə olunmuş fon çıxarıldı: {before - len(noises)} klip "
              f"({EXCLUDE_FROM_TEST})")
    envs = sorted(noises["environment"].unique())
    print(f"{args.split}: {len(clips)} klip, {len(noises)} noise klipi, mühitlər: {envs}")

    noise_cache = {}
    def get_noise(path):
        if path not in noise_cache:
            noise_cache[path] = load(path)
        return noise_cache[path]

    out_root = f"data/processed/robust/{args.split}"
    rows = []

    # 0) Təmiz (clean) — orijinal fayllar, heç nə dəyişmir
    for r in clips.itertuples():
        rows.append(dict(file_id=r.file_id, orig_file_id=r.file_id, path=r.path,
                         label=r.label, label_id=r.label_id, split=args.split,
                         condition="clean", snr_db=np.nan, noise_id="", environment="",
                         duration_s=r.duration_s))

    # 1) Səs-küylü versiyalar
    for snr in SNRS:
        os.makedirs(f"{out_root}/snr{snr}", exist_ok=True)
        for r in tqdm(clips.itertuples(), total=len(clips), desc=f"SNR {snr} dB"):
            # hər (klip, SNR) üçün öz sabit seed-i -> sıradan asılı deyil
            rng = np.random.default_rng([SEED, snr + 100, zlib.crc32(r.file_id.encode())])
            env = envs[rng.integers(len(envs))]                    # mühitlər bərabər paylansın
            cand = noises[noises["environment"] == env]
            nrow = cand.iloc[rng.integers(len(cand))]
            out_path = f"{out_root}/snr{snr}/{r.file_id}.wav"
            # həmişə yenidən yaz: noise manifesti dəyişərsə, köhnə qarışıq qalmasın
            mix = mix_at_snr(load(r.path), get_noise(nrow["path"]), snr, rng)
            sf.write(out_path, mix, SR, subtype="PCM_16")
            rows.append(dict(file_id=f"{r.file_id}__snr{snr}", orig_file_id=r.file_id,
                             path=out_path, label=r.label, label_id=r.label_id,
                             split=args.split, condition=f"snr{snr}", snr_db=snr,
                             noise_id=nrow["noise_id"], environment=env,
                             duration_s=r.duration_s))

    # 2) Yalnız fon (yanlış bildiriş testi üçün) — hədəf səs yoxdur, label = other
    for r in noises.itertuples():
        rows.append(dict(file_id=r.noise_id, orig_file_id=r.noise_id, path=r.path,
                         label="other", label_id=0, split=args.split,
                         condition="noise_only", snr_db=np.nan, noise_id=r.noise_id,
                         environment=r.environment, duration_s=r.duration_s))

    out = pd.DataFrame(rows)
    out_csv = f"manifest/robust_{args.split}.csv"
    out.to_csv(out_csv, index=False)
    print(f"\nYazıldı: {out_csv}  ({len(out)} sətir)")
    print(out.groupby("condition").agg(klip=("file_id", "size"),
                                       saat=("duration_s", lambda d: round(d.sum() / 3600, 2))))


if __name__ == "__main__":
    main()
