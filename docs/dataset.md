# HomeSound dataset

Məsul: Ü1. Son yenilənmə: 2 dekabr 2026.

## 1. Siniflər

Rəqəmlər `configs/class_map.json` faylındadır. Bütün kod (training, inference, tətbiq) bu fayldan oxuyur.

| ID | Sinif | Tərif | Daxil deyil |
|---|---|---|---|
| 0 | other | Hədəf olmayan ev səsləri və fon (TV, danışıq, mətbəx, küçə, maşın siqnalı). Bildiriş yoxdur. | — |
| 1 | door_knock | Qapının insan tərəfindən döyülməsi. | Masa döyülməsi (çətin mənfi, other) |
| 2 | doorbell | Ev girişinin zəngi. | Telefon zəngi, kilsə zəngi |
| 3 | alarm | Ev siqnal səsləri: saat/taymer alarmı və tüstü detektoru. | Maşın siqnalı, sirena, telefon |

**Qərar (1 dekabr, data auditi):** FSD50K-da tüstü detektoru üçün ayrıca etiket yoxdur;
teqlərə görə yalnız 14 klip tapıldı. Ayrıca sinif üçün kifayət etmədiyindən tüstü detektoru
səsləri `alarm` sinfinə birləşdirildi. Prototip sertifikatlı yanğın xəbərdarlığı sistemi deyil.

## 2. Qovluq quruluşu

```
data/raw/ESC-50/            orijinal ESC-50 (dəyişdirilmir)
data/raw/FSD50K/            orijinal FSD50K (dəyişdirilmir)
data/raw/extra_sounds/      komandanın əlavə səs paketi (dəyişdirilmir)
data/processed/wav16k/      16 kHz mono WAV (model bunu oxuyur)
manifest/data_manifest.csv  bütün səslərin siyahısı (repoda saxlanılır)
docs/data_audit/            audit və dinləmə nəticələri (repoda saxlanılır)
```

`data/` qovluğu GitHub-a yüklənmir (.gitignore). Manifest və audit faylları isə kiçikdir və repodadır.

## 3. Datanı əldə etmək

| Mənbə | Haradan | Hara |
|---|---|---|
| ESC-50 | `git clone --depth 1 https://github.com/karolpiczak/ESC-50.git` | `data/raw/ESC-50/` |
| FSD50K metadata | Zenodo record 4060432: `FSD50K.ground_truth.zip`, `FSD50K.metadata.zip` | `data/raw/FSD50K/` |
| FSD50K audio | Zenodo record 4060432: `FSD50K.dev_audio.*`, `FSD50K.eval_audio.*` (~30 GB) | `data/raw/FSD50K/` |
| Əlavə səslər | Komandanın paketi `HomeSound_U1_Yeni_Sesler_2.zip` (Ü1-dən soruşun) | `data/raw/extra_sounds/` |

## 4. Manifest sütunları (`manifest/data_manifest.csv`)

| Sütun | Məna | Nümunə |
|---|---|---|
| file_id | unikal ID: mənbə + orijinal ID | fsd_12345, esc_1-100032-A-0 |
| source | data mənbəyi | fsd50k, esc50, freesound, realdesed, bigsoundbank, home |
| source_id | mənbədəki orijinal ID | 12345 |
| group_id | eyni split-də qalmalı olan qrup | fsd_up_<uploader>, esc_src_100032 |
| path | audio faylın yolu (repo kökündən) | data/processed/wav16k/fsd_12345.wav |
| label | sinif adı | doorbell |
| label_id | class_map-dakı rəqəm | 2 |
| split | train / val / test | train |
| duration_s | müddət (saniyə); FSD50K üçün audio çevriləndə doldurulur | 4.8 |
| license | lisenziya | CC-BY |

Ev qeydləri üçün əlavə sütunlar (planlaşdırılır): home_id, session_id.

## 5. Manifesti yenidən qurmaq

Sıra vacibdir:

1. `python src/data/build_manifest.py` — ESC-50 + FSD50K əsas manifest
2. `python src/data/add_extra_sounds.py` — dinlənib qəbul edilən əlavə səslər
3. `python src/data/check_split.py` — leakage yoxlaması, nəticə: LEAKAGE YOXDUR

Data auditini təkrarlamaq: `python src/data/audit_sources.py` (nəticə `docs/data_audit/`).

## 6. Split qaydası

- FSD50K: rəsmi bölgü saxlanılır (train → train, val → val, eval → test).
- ESC-50: fold 1–3 train, fold 4 val, fold 5 test.
- RealDESED: rəsmi bölgü saxlanılır. Digər əlavə səslər: komandanın təklif etdiyi bölgü (seed 42).
- Qrup (group_id): FSD50K və Freesound-da müəllif (uploader), ESC-50-də orijinal Freesound səsi.
  Bir qrupun bütün klipləri eyni split-dədir.
- Leakage düzəlişləri (1 dekabr):
  - 78 ESC-50 klipi çıxarıldı: eyni Freesound səsi FSD50K-da da var idi.
  - "other" üçün FSD50K seçimində ESC-50-də olan səslər seçilmir.
  - 50 klip çoxluq qaydası ilə qrupunun əsas split-inə köçürüldü.
- "other" üçün FSD50K-dan təsadüfi 2500 klip (seed 42) + 183 maşın siqnalı (çətin mənfi).
  "Alarm" etiketli, amma teqi olmayan 610 klip heç bir sinfə daxil edilmədi (qeyri-müəyyən).

## 7. Əlavə səslər (2 dekabr)

- Mənbə: komandanın hazırladığı paket (RealDESED, Freesound, BigSoundBank,
  Wikimedia Commons), 205 səs, 16 kHz mono.
- 113 səs əl ilə dinləndi, 76-sı qəbul edildi: alarm 29/37, doorbell 47/76.
- RealDESED train-in 20 səslik nümunəsində 40% rədd çıxdı. Ona görə
  dinlənməyən 92 RealDESED train səsi daxil edilmədi.
- Uzun alarm fayllarında zəngin olduğu hissə kəsildi. 8 faylda interval
  yazılmadı və bütün fayl götürüldü (tıqqıltı/sükut ola bilər).
- Qəbul edilənlər: alarm 29 (Freesound 26, BigSoundBank 3), doorbell 47
  (RealDESED 26, Freesound 19, BigSoundBank 2).
- Qərarlar: `docs/data_audit/dinleme_yeni_sesler.csv`

## 8. Etiket keyfiyyəti (dinləmə yoxlaması)

Hər sinifdən təsadüfi 20 FSD50K səsi dinləndi (seed 42):

| Sinif | Düzgün | Faiz |
|---|---|---|
| doorbell | 17/20 | 85% |
| alarm | 16/20 | 80% |
| door_knock | 13/20 | 65% |

door_knock: FSD50K-nın "Knock" etiketi masa, stəkan kimi qapı olmayan
döyülmələri də əhatə edir. Başlıq/teqlərə görə süzgəc planlaşdırılır.
Fayl: `docs/data_audit/listening_check.csv`

## 9. Yekun say (manifest, 2 dekabr)

| Sinif | train | val | test | Cəmi |
|---|---|---|---|---|
| other | 3102 | 553 | 924 | 4579 |
| door_knock | 233 | 46 | 106 | 385 |
| doorbell | 122 | 32 | 37 | 191 |
| alarm | 104 | 22 | 27 | 153 |
| **Cəmi** | 3561 | 653 | 1094 | 5308 |

Təxminən 67% train, 12% validation, 21% test. Akademiyanın 5.000 klip tələbi ödənir.

## 10. Lisenziyalar

Hamısı Creative Commons və ya public domain-dir. CC-BY səslər üçün müəllif göstərilməlidir
(FSD50K metadata-sında və `REVIEW.csv`-də var). ESC-50 (CC-BY-NC) və FSD50K-dakı CC-BY-NC /
Sampling+ səslər kommersiya məhsulunda istifadə edilə bilməz; real məhsul üçün çıxarılmalıdır.

## 11. Məlum məhdudiyyətlər

- door_knock etiketlərinin ~35%-i qapı döyülməsi deyil (bax §8).
- Validation kiçikdir (alarm 22, doorbell 32); ev qeydləri ilə gücləndiriləcək.
- FSD50K klipləri üçün `duration_s` hələ boşdur (audio çevrilməsində doldurulacaq).
- Audio əsaslı dublikat yoxlaması (SHA-256) hələ edilməyib.
