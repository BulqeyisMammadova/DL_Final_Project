# tests/test_data.py
# W1 data testləri. Səs faylı TƏLƏB ETMİR: yalnız repodakı manifestləri, class_map-ı
# və süni səsi yoxlayır, ona görə GitHub CI-da (data/ olmadan) da işləyir.
#
# İşə salma (repo kökündən):  python -m pytest tests/ -v

import json
import numpy as np
import pandas as pd
import pytest

CLASS_MAP = "configs/class_map.json"
MANIFEST = "manifest/data_manifest.csv"
NOISE = "manifest/noise_manifest.csv"

EXPECTED_CLASSES = {"other": 0, "door_knock": 1, "doorbell": 2, "alarm": 3, "baby_cry": 4}
MANIFEST_COLUMNS = ["file_id", "source", "source_id", "group_id", "path", "label",
                    "label_id", "split", "duration_s", "license", "sha256"]
NOISE_COLUMNS = ["noise_id", "path", "source", "source_id", "group_id", "environment",
                 "duration_s", "license", "split"]
SPLITS = {"train", "val", "test"}


@pytest.fixture(scope="module")
def class_map():
    with open(CLASS_MAP) as f:
        return json.load(f)


@pytest.fixture(scope="module")
def manifest():
    return pd.read_csv(MANIFEST, dtype={"source_id": str})


@pytest.fixture(scope="module")
def noise():
    return pd.read_csv(NOISE, dtype={"source_id": str})


# --- 1. Sinif xəritəsi ---
def test_class_map_is_5class_v1(class_map):
    # İlk dörd ID dəyişməməlidir; baby_cry = 4 (plan v3)
    assert class_map == EXPECTED_CLASSES


# --- 2. Data manifesti ---
def test_manifest_columns(manifest):
    missing = set(MANIFEST_COLUMNS) - set(manifest.columns)
    assert not missing, f"Çatışmayan sütunlar: {missing}"


def test_labels_match_class_map(manifest, class_map):
    assert set(manifest["label"]) == set(class_map), "Manifestdə hər 5 sinif olmalıdır"
    wrong = manifest[manifest["label"].map(class_map) != manifest["label_id"]]
    assert wrong.empty, f"label və label_id uyğun deyil:\n{wrong.head()}"


def test_splits_valid(manifest):
    assert set(manifest["split"]) == SPLITS


def test_file_ids_unique(manifest):
    assert manifest["file_id"].is_unique


def test_no_group_in_two_splits(manifest):
    # Leakage qaydası: eyni qrup (müəllif / orijinal səs) yalnız bir split-də
    n = manifest.groupby("group_id")["split"].nunique()
    assert (n == 1).all(), f"Bir neçə split-ə düşən qruplar: {list(n[n > 1].index[:5])}"


def test_no_duplicate_audio(manifest):
    # Eyni məzmunlu (eyni SHA-256) iki səs olmamalıdır
    assert manifest["sha256"].notna().all(), "SHA-256 boşdur: prepare_audio.py işə salınmayıb"
    assert manifest["sha256"].is_unique


def test_no_missing_values(manifest):
    for col in ["path", "label", "split", "duration_s", "license", "group_id"]:
        assert manifest[col].notna().all(), f"'{col}' sütununda boş xana var"
    assert (manifest["duration_s"] > 0).all()


def test_every_class_in_every_split(manifest):
    ct = pd.crosstab(manifest["label"], manifest["split"])
    assert (ct > 0).all().all(), f"Hansısa sinif bir split-də yoxdur:\n{ct}"


def test_course_size_requirement(manifest):
    # Kurs: ən azı 10 saat VƏ YA 5.000 klip
    assert len(manifest) >= 5000 or manifest["duration_s"].sum() >= 10 * 3600


# --- 3. Fon manifesti (W2 üçün) ---
def test_noise_columns(noise):
    missing = set(NOISE_COLUMNS) - set(noise.columns)
    assert not missing, f"Çatışmayan sütunlar: {missing}"


def test_noise_environments(noise):
    assert set(noise["environment"]) == {"tv_speech", "kitchen", "fan", "street"}


def test_noise_groups_not_split(noise):
    assert (noise.groupby("group_id")["split"].nunique() == 1).all()


def test_noise_not_in_data_manifest(noise, manifest):
    # Fon səsi data manifestində də olmamalıdır (eyni klip həm "other", həm fon olmasın)
    used = set(manifest.loc[manifest["source"] == "fsd50k", "source_id"])
    # ESC-50 klipləri də Freesound yazılarıdır: group_id = esc_src_<Freesound ID>
    used |= set(manifest.loc[manifest["source"] == "esc50", "group_id"]
                .str.replace("esc_src_", "", regex=False))
    overlap = set(noise.loc[noise["source"] == "fsd50k", "source_id"]) & used
    assert not overlap, f"Həm fonda, həm manifestdə olan kliplər: {list(overlap)[:5]}"


def test_noise_split_matches_main(noise, manifest):
    # Eyni müəllif (group_id) həm fonda, həm əsas manifestdə varsa, split eyni olmalıdır.
    # Əks halda: əsas testdəki müəllifin fonu train augmentation-a düşür -> leakage.
    main_split = manifest.groupby("group_id")["split"].first()
    both = noise[noise["group_id"].isin(main_split.index)]
    bad = both[both["split"] != both["group_id"].map(main_split)]
    assert bad.empty, f"{bad['group_id'].nunique()} qrup fərqli split-dədir: {bad['group_id'].unique()[:5]}"


# --- 4. MFCC (süni səslə) ---
def test_mfcc_returns_80_numbers():
    from src.baseline.features import mfcc_80_from_audio, SR
    t = np.arange(SR) / SR                          # 1 saniyə
    audio = 0.5 * np.sin(2 * np.pi * 440 * t)       # 440 Hz ton
    x = mfcc_80_from_audio(audio)
    assert x.shape == (80,)
    assert np.isfinite(x).all()


def test_mfcc_handles_very_short_audio():
    from src.baseline.features import mfcc_80_from_audio
    x = mfcc_80_from_audio(np.zeros(100))           # 100 nümunə < 25 ms
    assert x.shape == (80,)
