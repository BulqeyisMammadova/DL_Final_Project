# HomeSound dataset


## 1. Siniflər

Rəqəmlər `configs/class_map.json` faylındadır. Bütün kod (training, inference, tətbiq) bu fayldan oxuyur.

| ID | Sinif | Tərif | Daxil deyil |
|---|---|---|---|
| 0 | other | Hədəf olmayan ev səsləri və fon (TV, danışıq, mətbəx, küçə, maşın siqnalı, uşaq gülüşü/danışığı). Bildiriş yoxdur. | — |
| 1 | door_knock | Qapının insan tərəfindən döyülməsi. | 
| 2 | doorbell | Ev girişinin zəngi. | Telefon zəngi|
| 3 | alarm | Ev siqnal səsləri: saat/taymer alarmı və tüstü detektoru. | Maşın siqnalı, sirena, telefon, sənaye/gəmi alarmları |
| 4 | baby_cry | Körpə və kiçik uşaq ağlaması. | Böyük insan ağlaması, uşaq gülüşü, körpə danışığı (babble), layla, cizgi filmi səsləri |



## 2. Qovluq quruluşu

```
data/raw/ESC-50/              orijinal ESC-50
data/raw/FSD50K/              orijinal FSD50K (audio + metadata)
data/raw/extra_sounds/        komandanın əlavə səs paketi
data/raw/donateacry-corpus/   Donate-a-Cry korpusu
data/raw/tut_rare/            TUT Rare Sound Events 2017 (babycry)
data/raw/bigsoundbank/        BigSoundBank alarm səsləri (CC0)
data/processed/wav16k/        16 kHz mono WAV (data manifesti)
data/processed/noise16k/      16 kHz mono WAV (fon paketi)
data/processed/robust/        səs-küy qatılmış val/test (eval skripti yaradır)
manifest/data_manifest.csv    bütün səslərin siyahısı (repoda)
manifest/noise_manifest.csv   fon səslərinin siyahısı (repoda)
manifest/robust_val.csv       səs-küylü val dəsti: hansı klip, hansı fon, hansı SNR (repoda)
docs/data_audit/              audit və dinləmə nəticələri (repoda)
```


## 3. Datanı əldə etmək

| Mənbə | Haradan | Hara |
|---|---|---|
| ESC-50 | `git clone --depth 1 https://github.com/karolpiczak/ESC-50.git` | `data/raw/ESC-50/` |
| FSD50K | Zenodo 4060432: `FSD50K.ground_truth.zip`, `FSD50K.metadata.zip`, `FSD50K.dev_audio.z01–z05 + .zip`, `FSD50K.eval_audio.z01 + .zip` (~30 GB). Hissələri birləşdirmək: `zip -s 0 FSD50K.dev_audio.zip --out dev_full.zip && unzip -q dev_full.zip` (eval üçün eyni) | `data/raw/FSD50K/` |
| Əlavə səslər | `HomeSound_U1_Yeni_Sesler_2.zip` (W1-dən) | `data/raw/extra_sounds/` |
| Donate-a-Cry | `git clone --depth 1 https://github.com/gveres/donateacry-corpus.git` | `data/raw/donateacry-corpus/` |
| TUT Rare 2017 | Zenodo 401395: `TUT-rare-sound-events-2017-development.source_data_events.zip` (639 MB) | `data/raw/tut_rare/` |
| BigSoundBank | bigsoundbank.com (CC0), siyahı: `docs/data_audit/listening_check_bsb_alarm.csv` (sütun `file`) | `data/raw/bigsoundbank/` |

## 4. Bir əmrlə yenidən qurmaq

Sıra vacibdir:

```
python src/data/build_manifest.py      # ESC-50 + FSD50K
python src/data/add_extra_sounds.py    # dinlənib qəbul edilən əlavə səslər
python src/data/add_donateacry.py      # Donate-a-Cry (baby_cry)
python src/data/add_tut_babycry.py     # TUT 2017 (baby_cry)
python src/data/add_bsb_alarm.py       # BigSoundBank (alarm, dinlənib qəbul edilən 21)
python src/data/prepare_audio.py       # 16 kHz mono, müddət, SHA-256
python src/data/check_split.py         # leakage yoxlaması -> LEAKAGE YOXDUR
python src/data/build_noise_manifest.py
python src/data/align_noise_split.py    # fon split-i əsas manifestə uyğun (idempotent)
python src/baseline/features.py
python src/baseline/train_baseline.py
python src/baseline/learning_curve.py
pytest tests/ -v                       # 17 test (GitHub Actions-da da işləyir)
```

Audit skriptləri: `audit_sources.py`, `audit_baby_cry.py`, `audit_alarm_unknown.py`.

## 5. Manifest sütunları (`manifest/data_manifest.csv`)

| Sütun | Məna | Nümunə |
|---|---|---|
| file_id | unikal ID: mənbə prefiksi + orijinal ID | fsd_12345, esc_1-100032-A-0, dac_..., tut_107351_03, bsb_0172 |
| source | mənbə | fsd50k, esc50, freesound, realdesed, bigsoundbank, donateacry, tut_rare |
| source_id | mənbədəki orijinal ID (TUT: ID:başlanğıc-son) | 12345 |
| group_id | eyni split-də qalmalı qrup | fsd_up_<müəllif>, esc_src_<id>, dac_<app_id> |
| path | 16 kHz mono WAV-ın yolu | data/processed/wav16k/fsd_12345.wav |
| label / label_id | sinif adı / class_map rəqəmi | baby_cry / 4 |
| split | train / val / test | train |
| duration_s | müddət (saniyə) | 4.8 |
| license | lisenziya | CC-BY |
| sha256 | 16 kHz faylın SHA-256-ı (dublikat yoxlaması) | 9bc3... |

Ev qeydləri toplanmadı (bax §13).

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
| BigSoundBank | alarm | dinlənib qəbul edilən 21 (31-dən); bir müəllif → bir qrup (`bsb_joseph_sardin`), train |
| Donate-a-Cry | baby_cry | KTH-nin təmizlədiyi siyahı ∩ 16 kHz iOS orijinalları; 2 yaşdan böyük çıxarılıb (179) |
| TUT Rare 2017 | baby_cry | `valid_segments` hissələri kəsilib; FSD50K/ESC-50-də olan 15 yazı çıxarılıb (19 yazı → 99 klip) |


## 7. Split qaydası

- FSD50K: rəsmi bölgü (train → train, val → val, eval → test). ESC-50: fold 1–3 train, 4 val, 5 test.
- RealDESED: rəsmi bölgü. Donate-a-Cry və TUT: qrup üzrə ~70/15/15 (seed 42).
- Qrup: FSD50K/Freesound/TUT-da müəllif, ESC-50-də orijinal Freesound səsi, Donate-a-Cry-da app quraşdırması (ailə).
  Bir qrupun bütün klipləri eyni split-dədir (çoxluq qaydası).
- ESC-50 və FSD50K-da eyni Freesound səsi varsa, ESC-50 parçası çıxarılır (90 klip).
- Yoxlama: `check_split.py` (qrup, təkrar ID, datasetlər arası təkrar) və SHA-256 (eyni məzmun) → problem yoxdur.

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
| BigSoundBank alarm (31) | 21/31 | listening_check_bsb_alarm.csv |
| Fon paketi (hər mühitdən 5) | 20/20 hədəf səs yoxdur | listening_check_noise.csv |

## 9. Yekun say (5class-v1)

| Sinif | train | val | test | Cəmi |
|---|---|---|---|---|
| other | 3074 | 542 | 911 | 4527 |
| baby_cry | 257 | 54 | 55 | 366 |
| door_knock | 233 | 39 | 90 | 362 |
| doorbell | 123 | 31 | 37 | 191 |
| alarm | 155 | 21 | 31 | 207 |
| **Cəmi** | 3842 | 687 | 1124 | **5653** |

Ümumi müddət: **10,41 saat**. SHA-256: eyni məzmunlu səs yoxdur. Kurs ölçüsü (10 saat və ya 5.000 klip) ödənir.

baby_cry mənbə payı: Donate-a-Cry 179 (49%), digər mənbələr 187 (51%: TUT 99, FSD50K 60, ESC-50 28).

alarm mənbə payı: FSD50K 143, Freesound 26, BigSoundBank 24, ESC-50 14.

## 10. Fon paketi (`manifest/noise_manifest.csv`) — W2 üçün

Mənbə: data manifestində istifadə olunmayan FSD50K klipləri, ≥ 3 s, hədəf/oxşar etiketlər çıxarılıb,
hər mühitdən ən çox 150 (seed 42). Split müəllif üzrə (train fonları yalnız təlimdə).
Müəllif əsas manifestdə də varsa, split **əsas manifestdən** götürülür (15 dek düzəlişi, W2-nin tapıntısı:
103 qrup / 152 klip fərqli split-də idi → augmentation zamanı leakage riski). Həmçinin ESC-50 klipi ilə **eyni Freesound
yazısı** olan 5 fon klipi çıxarıldı (566 → 561). `align_noise_split.py`; testlər: `test_noise_split_matches_main`,
`test_noise_not_in_data_manifest` (ESC-50 daxil).

| Mühit | FSD50K etiketləri | train | val | test | Cəmi |
|---|---|---|---|---|---|
| fan | Mechanical_fan | 83 | 6 | 27 | 116 |
| kitchen | Dishes, Cutlery, Frying, Boiling, Water_tap | 95 | 13 | 42 | 150 |
| street | Traffic_noise, Car_passing_by | 95 | 8 | 45 | 148 |
| tv_speech | Speech, Conversation, Chatter | 97 | 7 | 43 | 147 |
| **Cəmi** | | 370 | 34 | 157 | **561** (2,38 saat, 392 müəllif; val 8 dəq, test 36 dəq) |

Sütunlar: noise_id, path, source, source_id, group_id, environment, duration_s, license, split.

## 11. Baseline (B0) — validation

MFCC 40 (mean + std = 80), StandardScaler (yalnız train-də fit) + LogisticRegression, seed 42. Test istifadə olunmayıb.

| Model | Macro-F1 | other | door_knock | doorbell | alarm | baby_cry |
|---|---|---|---|---|---|---|
| B0 | **0,646** | 0,929 | 0,525 | 0,468 | 0,500 | 0,808 |
| B0 balanced | 0,542 | 0,790 | 0,467 | 0,444 | 0,258 | 0,752 |

**Mənbəyə görə recall (qısayol yoxlaması).** baby_cry əvvəl Donate-a-Cry-da 96%, digər mənbələrdə 36% tapılırdı:
model "ağlamanı" yox, "iPhone mikrofonunu" öyrənirdi. TUT əlavə olunandan sonra digər mənbələr 63%-ə qalxdı.

**Alarm learning curve** (`runs/baseline/learning_curve_alarm/`, 3 seed: 17/42/2026): train alarm payı
25/50/75/100% → alarm F1 0,365 / 0,415 / 0,443 / 0,500. Əyri doymayıb (daha çox data kömək edər).
Amma +21 BigSoundBank alarmı B0-u dəyişmədi (0,646): hamısı bir müəllifdən → **müxtəliflik saydan vacibdir**.

## 12. Səs-küy testi (ev yazıları əvəzinə)

Skriptlər: `src/eval/make_robust_set.py` (seed 42), `predict_b0.py`, `score_robust.py`.
Val/test kliplərinə həmin split-in fon səsi qatılır (fan/kitchen/street/tv_speech, bərabər), SNR 20 / 10 / 0 dB.
`noise_only` = yalnız fon (hədəf yoxdur) → yanlış bildiriş testi. Hesablama klip səviyyəsindədir.
Bütün modellər eyni faylları alır (sabit seed) və eyni prediction formatını yazır:
`file_id, split, true_id, pred_id, p_other, p_door_knock, p_doorbell, p_alarm, p_baby_cry`.

B0, validation (`runs/baseline/B0_mfcc_logreg/robust_val.csv`):

| Şərt | Macro-F1 | Event recall | knock | doorbell | alarm | baby_cry | Yanlış bildiriş/saat |
|---|---|---|---|---|---|---|---|
| clean | 0,646 | 52,4% | 41,0% | 35,5% | 33,3% | 77,8% | 15,5 (other klipləri) |
| SNR 20 dB | 0,441 | 27,6% | 2,6% | 19,4% | 14,3% | 55,6% | 2,1 |
| SNR 10 dB | 0,407 | 20,0% | 5,1% | 12,9% | 19,0% | 35,2% | 3,1 |
| SNR 0 dB | 0,300 | 10,3% | 2,6% | 3,2% | 9,5% | 20,4% | 3,1 |
| noise_only | — | — | — | — | — | — | 7,5 (0,13 saat, 1 səhv) |

Nəticə: B0 səs-küydə çökür (event recall 52% → 10%); səs-küydə yanlış bildirişin azalması yaxşılaşma deyil — model
əsasən "other" deyir. (Noise split düzəlişindən sonrakı nəticələr; clean dəyişməyib.)
Plan hədəfləri (event recall ≥ 85%, ≤ 2 yanlış bildiriş/saat) B0-da ödənmir.

## 13. Məhdudiyyətlər

- **Real ev yazıları yoxdur.** Bütün səslər internet datasetlərindəndir (başqa mikrofonlar); ESP8266 mikrofonu ilə
  domain shift ölçülməyib. Əvəzində §12-dəki səs-küy testi edildi.
- FSD50K etiketləri zəifdir (label smearing); dinləmə yoxlamaları 60–85% dəqiqlik göstərir, qalan səhvlər var.
- Hədəf siniflər azdır (alarm 207, doorbell 191); val/testdə bəzi mənbələr 2–5 klipdir → mənbəyə görə recall qeyri-dəqiqdir.
- ESC-50 metadata-sında müəllif yoxdur → ESC kliplərinin müəllifi ilə fon müəllifinin üst-üstə düşməsi yoxlana bilmir
  (eyni Freesound yazısı yoxlanılır və çıxarılıb).
- `noise_only` val-da cəmi ~8 dəqiqədir (test-də 36 dəq) → val üzrə yanlış bildiriş/saat çox kobud təxmindir.

## 14. Lisenziyalar

ESC-50: CC-BY-NC. FSD50K və Freesound: CC0 / CC-BY / CC-BY-NC / Sampling+ (klip üzrə). TUT: CC0 / CC-BY / CC-BY-NC.
Donate-a-Cry: ODbL 1.0 + DbCL 1.0. BigSoundBank: CC0. Əlavə paket: CC0 / CC-BY (REVIEW.csv). CC-BY üçün müəllif göstərilməlidir
(metadata-da var). NC və Sampling+ səslər kommersiya məhsulunda istifadə edilə bilməz.

