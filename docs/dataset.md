# HomeSound dataset

Məsul: W1. Versiya: **5class-v1** (6 dekabr 2026). Plan: v3.

## 1. Siniflər

Rəqəmlər `configs/class_map.json` faylındadır. Bütün kod (training, inference, tətbiq) bu fayldan oxuyur.
İlk dörd ID dəyişməyib; `baby_cry` plan v3 ilə əlavə olunub.

| ID | Sinif | Tərif | Daxil deyil |
|---|---|---|---|
| 0 | other | Hədəf olmayan ev səsləri və fon (TV, danışıq, mətbəx, küçə, maşın siqnalı, uşaq gülüşü/danışığı). Bildiriş yoxdur. | — |
| 1 | door_knock | Qapının insan tərəfindən döyülməsi. | Masa döyülməsi (çətin mənfi) |
| 2 | doorbell | Ev girişinin zəngi. | Telefon zəngi, kilsə zəngi |
| 3 | alarm | Ev siqnal səsləri: saat/taymer alarmı və tüstü detektoru. | Maşın siqnalı, sirena, telefon, sənaye/gəmi alarmları |
| 4 | baby_cry | Körpə və kiçik uşaq ağlaması. | Böyük insan ağlaması, uşaq gülüşü, körpə danışığı (babble), layla, cizgi filmi səsləri |

Qərarlar:
- FSD50K-da tüstü detektoru üçün ayrıca etiket yoxdur (teqlərə görə 14 klip). Ayrıca sinif üçün kifayət etmədiyindən
  tüstü detektoru `alarm` sinfinə daxil edildi. Prototip sertifikatlı yanğın xəbərdarlığı sistemi deyil.
- Model 5 sinifli single-label klassifikatordur. Bir neçə hədəf etiketi olan klip əsas təlimə daxil edilmir.

## 2. Qovluq quruluşu

```
data/raw/ESC-50/              orijinal ESC-50
data/raw/FSD50K/              orijinal FSD50K (audio + metadata)
data/raw/extra_sounds/        komandanın əlavə səs paketi
data/raw/donateacry-corpus/   Donate-a-Cry korpusu
data/raw/tut_rare/            TUT Rare Sound Events 2017 (babycry)
data/processed/wav16k/        16 kHz mono WAV (data manifesti)
data/processed/noise16k/      16 kHz mono WAV (fon paketi)
manifest/data_manifest.csv    bütün səslərin siyahısı (repoda)
manifest/noise_manifest.csv   fon səslərinin siyahısı (repoda)
docs/data_audit/              audit və dinləmə nəticələri (repoda)
```

`data/` GitHub-a yüklənmir (.gitignore). Manifestlər və audit faylları repodadır.

## 3. Datanı əldə etmək

| Mənbə | Haradan | Hara |
|---|---|---|
| ESC-50 | `git clone --depth 1 https://github.com/karolpiczak/ESC-50.git` | `data/raw/ESC-50/` |
| FSD50K | Zenodo 4060432: `FSD50K.ground_truth.zip`, `FSD50K.metadata.zip`, `FSD50K.dev_audio.z01–z05 + .zip`, `FSD50K.eval_audio.z01 + .zip` (~30 GB). Hissələri birləşdirmək: `zip -s 0 FSD50K.dev_audio.zip --out dev_full.zip && unzip -q dev_full.zip` (eval üçün eyni) | `data/raw/FSD50K/` |
| Əlavə səslər | Komandanın paketi `HomeSound_U1_Yeni_Sesler_2.zip` (W1-dən) | `data/raw/extra_sounds/` |
| Donate-a-Cry | `git clone --depth 1 https://github.com/gveres/donateacry-corpus.git` | `data/raw/donateacry-corpus/` |
| TUT Rare 2017 | Zenodo 401395: `TUT-rare-sound-events-2017-development.source_data_events.zip` (639 MB) | `data/raw/tut_rare/` |

## 4. Bir əmrlə yenidən qurmaq

Sıra vacibdir:

```
python src/data/build_manifest.py      # ESC-50 + FSD50K
python src/data/add_extra_sounds.py    # dinlənib qəbul edilən əlavə səslər
python src/data/add_donateacry.py      # Donate-a-Cry (baby_cry)
python src/data/add_tut_babycry.py     # TUT 2017 (baby_cry)
python src/data/prepare_audio.py       # 16 kHz mono, müddət, SHA-256
python src/data/check_split.py         # leakage yoxlaması -> LEAKAGE YOXDUR
python src/data/build_noise_manifest.py
python src/baseline/features.py
python src/baseline/train_baseline.py
```

Audit skriptləri: `audit_sources.py`, `audit_baby_cry.py`, `audit_alarm_unknown.py`.

## 5. Manifest sütunları (`manifest/data_manifest.csv`)

| Sütun | Məna | Nümunə |
|---|---|---|
| file_id | unikal ID: mənbə prefiksi + orijinal ID | fsd_12345, esc_1-100032-A-0, dac_..., tut_107351_03 |
| source | mənbə | fsd50k, esc50, freesound, realdesed, bigsoundbank, donateacry, tut_rare |
| source_id | mənbədəki orijinal ID (TUT: ID:başlanğıc-son) | 12345 |
| group_id | eyni split-də qalmalı qrup | fsd_up_<müəllif>, esc_src_<id>, dac_<app_id> |
| path | 16 kHz mono WAV-ın yolu | data/processed/wav16k/fsd_12345.wav |
| label / label_id | sinif adı / class_map rəqəmi | baby_cry / 4 |
| split | train / val / test | train |
| duration_s | müddət (saniyə) | 4.8 |
| license | lisenziya | CC-BY |
| sha256 | 16 kHz faylın SHA-256-ı (dublikat yoxlaması) | 9bc3... |

Ev qeydləri üçün (planlaşdırılır): home_id, session_id, device.

## 6. Mənbələr və seçim qaydaları

| Mənbə | Siniflər | Seçim |
|---|---|---|
| ESC-50 | hamısı | `door_wood_knock`→door_knock, `clock_alarm`→alarm, `crying_baby`→baby_cry, qalan 47 sinif→other |
| FSD50K `Knock` | door_knock | yalnız başlıq/teqdə "qapı" sözü olanlar (door, puerta, Tür, kapı...) |
| FSD50K `Doorbell` | doorbell | `Knock` olmayan; `Alarm` valideyn etiketidir, mane olmur |
| FSD50K `Alarm` | alarm | Telefon/siren/maşın siqnalı çıxarılır; teqdə saat/taymer/tüstü sözü olanlar + dinlənib qəbul edilən 33 klip |
| FSD50K `Crying_and_sobbing` | baby_cry | yalnız dinlənib qəbul edilənlər (60) |
| FSD50K digər | other | təsadüfi 2500 (seed 42) + 183 maşın siqnalı; Alarm/ağlama etiketli kliplər seçilmir |
| Komandanın paketi | alarm, doorbell | dinlənib qəbul edilən 76 klip; uzun alarmlarda zəng hissəsi kəsilib |
| Donate-a-Cry | baby_cry | KTH-nin təmizlədiyi siyahı ∩ 16 kHz iOS orijinalları; 2 yaşdan böyük çıxarılıb (179) |
| TUT Rare 2017 | baby_cry | `valid_segments` hissələri kəsilib; FSD50K/ESC-50-də olan 15 yazı çıxarılıb (19 yazı → 99 klip) |

**Donate-a-Cry və 8 kHz:** təmizlənmiş versiya 8 kHz-dir. 8 kHz-də 4 kHz-dən yuxarı tezlik olmadığı üçün model
"yüksək tezlik yoxdur = ağlama" qısayolunu öyrənə bilərdi. Ona görə yalnız 16 kHz orijinallar istifadə olunur.

## 7. Split qaydası

- FSD50K: rəsmi bölgü (train → train, val → val, eval → test). ESC-50: fold 1–3 train, 4 val, 5 test.
- RealDESED: rəsmi bölgü. Donate-a-Cry və TUT: qrup üzrə ~70/15/15 (seed 42).
- Qrup: FSD50K/Freesound/TUT-da müəllif, ESC-50-də orijinal Freesound səsi, Donate-a-Cry-da app quraşdırması (ailə).
  Bir qrupun bütün klipləri eyni split-dədir (çoxluq qaydası).
- ESC-50 və FSD50K-da eyni Freesound səsi varsa, ESC-50 parçası çıxarılır (90 klip).
- Yoxlama: `check_split.py` (qrup, təkrar ID, datasetlər arası təkrar) və SHA-256 (eyni məzmun) → problem yoxdur.
- Ev qeydləri (plan): 2 ev validation, 1 ev test.

## 8. Dinləmə yoxlamaları (etiket keyfiyyəti)

| Yoxlama | Nəticə | Fayl |
|---|---|---|
| FSD50K doorbell (20 təsadüfi) | 17/20 (85%) | listening_check.csv |
| FSD50K alarm, teqə görə (20) | 16/20 (80%) | listening_check.csv |
| FSD50K door_knock, süzgəcdən əvvəl (20) | 13/20 (65%) | listening_check.csv |
| FSD50K door_knock, süzgəcdən sonra (20 yeni) | 17/20 (85%) | listening_check_knock_v2.csv |
| Komandanın paketi (113) | 76 qəbul (alarm 29/37, doorbell 47/76) | dinleme_yeni_sesler.csv |
| RealDESED train nümunəsi (20) | 12/20 (60%) → dinlənməyən 92 klip daxil edilmədi | dinleme_yeni_sesler.csv |
| FSD50K ağlama, "baby" teqi (96) | 59/96 (61%) | listening_check_baby_cry.csv |
| FSD50K ağlama, unknown/both (28) | 1/28 | listening_check_baby_cry_v2.csv |
| FSD50K "unknown" alarm, süzgəcdən sonra (218) | 33/218 (15%) | listening_check_alarm_unknown.csv |
| Fon paketi (hər mühitdən 5) | 20/20 hədəf səs yoxdur | listening_check_noise.csv |

## 9. Yekun say (5class-v1)

| Sinif | train | val | test | Cəmi |
|---|---|---|---|---|
| other | 3074 | 542 | 911 | 4527 |
| baby_cry | 257 | 54 | 55 | 366 |
| door_knock | 233 | 39 | 90 | 362 |
| doorbell | 123 | 31 | 37 | 191 |
| alarm | 134 | 21 | 31 | 186 |
| **Cəmi** | 3821 | 687 | 1124 | **5632** |

Ümumi müddət: **10,32 saat**. SHA-256: eyni məzmunlu səs yoxdur. Kurs ölçüsü (10 saat və ya 5.000 klip) ödənir.
Qeyd: TUT-un 99 klipi 19 yazıdan kəsilib; kəsiklər unikal mənbə sayını artırmır.

baby_cry mənbə payı: Donate-a-Cry 179 (49%), digər mənbələr 187 (51%: TUT 99, FSD50K 60, ESC-50 28).

## 10. Fon paketi (`manifest/noise_manifest.csv`) — W2 üçün

Mənbə: data manifestində istifadə olunmayan FSD50K klipləri, ≥ 3 s, hədəf/oxşar etiketlər çıxarılıb,
hər mühitdən ən çox 150 (seed 42). Split müəllif üzrə (train fonları yalnız təlimdə).

| Mühit | FSD50K etiketləri | train | val | test | Cəmi |
|---|---|---|---|---|---|
| fan | Mechanical_fan | 88 | 14 | 14 | 116 |
| kitchen | Dishes, Cutlery, Frying, Boiling, Water_tap | 98 | 26 | 26 | 150 |
| street | Traffic_noise, Car_passing_by | 96 | 24 | 30 | 150 |
| tv_speech | Speech, Conversation, Chatter | 114 | 19 | 17 | 150 |
| **Cəmi** | | 396 | 83 | 87 | **566** (2,41 saat, 396 müəllif) |

Sütunlar: noise_id, path, source, source_id, group_id, environment, duration_s, license, split.

## 11. Baseline (B0) — validation

MFCC 40 (mean + std = 80), StandardScaler (yalnız train-də fit) + LogisticRegression, seed 42. Test istifadə olunmayıb.

| Model | Macro-F1 | other | door_knock | doorbell | alarm | baby_cry |
|---|---|---|---|---|---|---|
| B0 | **0,646** | 0,929 | 0,525 | 0,468 | 0,500 | 0,808 |
| B0 balanced | 0,542 | 0,790 | 0,467 | 0,444 | 0,258 | 0,752 |

(Cədvəldə sinif üzrə F1.) Seçim validation macro-F1-ə görə: **B0**. Class weighting recall-u artırır, amma
`other`-in 33%-i yalançı alert olur. Nəticələr: `runs/baseline/`.

**Mənbəyə görə yoxlama (shortcut learning):** baby_cry yalnız Donate-a-Cry ilə ⅔ idi; recall Donate-a-Cry-da 96%,
digər mənbələrdə 36% idi. TUT əlavə edildikdən sonra digər mənbələrdə 63%-ə qalxdı.

## 12. Lisenziyalar

ESC-50: CC-BY-NC. FSD50K və Freesound: CC0 / CC-BY / CC-BY-NC / Sampling+ (klip üzrə). TUT: CC0 / CC-BY / CC-BY-NC.
Donate-a-Cry: ODbL 1.0 + DbCL 1.0. Əlavə paket: CC0 / CC-BY (REVIEW.csv). CC-BY üçün müəllif göstərilməlidir
(metadata-da var). NC və Sampling+ səslər kommersiya məhsulunda istifadə edilə bilməz.

## 13. Məlum məhdudiyyətlər

- Taxta qapı və masa döyülməsi akustik olaraq oxşardır; sistem masa döyülməsinə alert verə bilər.
- alarm ən kiçik və ən çətin sinifdir (val 21); B0 recall 33%.
- baby_cry-ın yarısı bir mənbədəndir (Donate-a-Cry, telefon yazıları); model qismən mənbəni öyrənə bilər.
- Etiketlər zəifdir: dinləmədə FSD50K ağlama teqlərinin 61%-i, unknown alarmların 15%-i düzgün çıxdı.
- Validation kiçikdir; ev qeydləri ilə gücləndiriləcək.
