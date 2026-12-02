# HomeSound dataset

## Siniflər (class_map: configs/class_map.json)

| ID | Sinif | Tərif | Daxil deyil |
|---|---|---|---|
| 0 | other | Hədəf olmayan ev səsləri və fon (TV, danışıq, mətbəx, küçə, maşın siqnalı). Bildiriş yoxdur. | — |
| 1 | door_knock | Qapının insan tərəfindən döyülməsi. | Masa döyülməsi (çətin mənfi, other) |
| 2 | doorbell | Ev girişinin zəngi. | Telefon zəngi, kilsə zəngi |
| 3 | alarm | Ev siqnal səsləri: saat/taymer alarmı və tüstü detektoru. | Maşın siqnalı, sirena, telefon |

## Qovluq quruluşu

data/raw/ESC-50/            
data/raw/FSD50K/            
data/processed/wav16k/       
manifest/data_manifest.csv  

`data/` 

## Manifest sütunları (manifest/data_manifest.csv)

| Sütun | Məna | Nümunə |
|---|---|---|
| file_id | unikal ID: mənbə + orijinal ID | fsd_12345, esc_1-100032-A-0 |
| source | data mənbəyi | fsd50k, esc50, home |
| source_id | mənbədəki orijinal ID | 12345 |
| group_id | eyni split-də qalmalı olan qrup | fsd_up_<uploader>, esc_src_100032 |
| path | audio faylın yolu (repo kökündən) | data/processed/wav16k/fsd_12345.wav |
| label | sinif adı | doorbell |
| label_id | class_map-dakı rəqəm | 2 |
| split | train / val / test | train |
| duration_s | müddət (saniyə) | 4.8 |
| license | lisenziya | CC-BY |

Ev qeydləri üçün əlavə: home_id, session_id.





## Split qaydası

- FSD50K: rəsmi bölgü saxlanılır (train → train, val → val, eval → test).
- ESC-50: fold 1–3 train, fold 4 val, fold 5 test.
- Qrup (group_id): FSD50K-da müəllif (uploader), ESC-50-də orijinal Freesound səsi.
  Bir qrupun bütün klipləri eyni split-dədir.
- Leakage düzəlişləri :
  - 78 ESC-50 klipi çıxarıldı: eyni Freesound səsi FSD50K-da da var idi.
  - "other" üçün FSD50K seçimində ESC-50-də olan səslər seçilmir.
  - 50 klip çoxluq qaydası ilə qrupunun əsas split-inə köçürüldü.
- Yoxlama: `python src/data/check_split.py` → LEAKAGE YOXDUR.


| Sinif | train | val | test | Cəmi |
|---|---|---|---|---|
| other | 3102 | 553 | 924 | 4579 |
| door_knock | 233 | 46 | 106 | 385 |
| doorbell | 89 | 18 | 37 | 144 |
| alarm | 90 | 7 | 27 | 124 |
| **Cəmi** | 3514 | 624 | 1094 | 5232 |

Manifesti yenidən qurmaq: `python src/data/build_manifest.py`