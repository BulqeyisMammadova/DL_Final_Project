# HomeSound · W3 model seçimi və səs-küy sınağı

**Team 13 · 16 dekabr 2026 · Yalnız validation**
Təlim işləri 171 və 214, səs-küy sınağı 215. Sinif xəritəsi `5class-v1`. Yekun test açılmayıb.

[İnteraktiv hesabatı endir](./HomeSound_W3_215.html) · [Bütün göstəricilər](./analysis/metrics.csv) · [Siniflər](./analysis/per_class.csv) · [Səhvlər](./analysis/errors.csv) · [Protokol](./robust_val_215/protocol.json)

HTML faylını endirib brauzerdə açmaqla model və səs-küy səviyyəsini dəyişmək, səhv nümunələrini araşdırmaq və CSV endirmək mümkündür.

## Hansı qərar qaydasını seçərdik?

İki hədd qaydası arasında **`knock` HomeSound üçün əsas namizədimizdir**. Bu seçimdə siqnal və körpə ağlamasını daha az qaçırmağa üstünlük veririk. Təmiz səslərdə `knock` 21 siqnaldan 20-ni, 54 ağlama nümunəsindən 51-ni düzgün tanıdı. `free` üçün bu saylar 18 və 50 oldu. Əvəzində `free` 542 digər səsdə yanlış bildirişlərin sayını 24-dən 13-ə endirdi və ən yüksək təmiz Macro-F1 nəticəsini aldı.

| Şərait | Qayda | Macro-F1 | Düzgün hədəf / 145 | Siqnal / 21 | Ağlama / 54 | Döyülmə / 39 | Zəng / 31 | Yanlış / 542 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Təmiz | knock | 85,11% | 124 | 20 | 51 | 30 | 23 | 24 |
| Təmiz | free | 87,73% | 121 | 18 | 50 | 30 | 23 | 13 |
| 20 dB | knock | 75,38% | 100 | 18 | 48 | 15 | 19 | 19 |
| 20 dB | free | 78,08% | 99 | 17 | 48 | 15 | 19 | 10 |
| 10 dB | knock | 70,34% | 86 | 16 | 43 | 10 | 17 | 16 |
| 10 dB | free | 70,90% | 82 | 15 | 40 | 10 | 17 | 10 |
| 0 dB | knock | 55,82% | 59 | 12 | 33 | 4 | 10 | 14 |
| 0 dB | free | 56,39% | 56 | 10 | 32 | 4 | 10 | 9 |

Üç səs-küy səviyyəsini birlikdə saydıqda `knock` 63 siqnal təqdimatından 46-nı və 162 ağlama təqdimatından 124-nü düzgün tanıdı. `free` üçün nəticə 42 və 120 oldu. **8 əlavə düzgün tanınma 20 əlavə yanlış bildirişlə müşayiət olundu** (49 və 29). Eyni 687 klip üç dəfə fərqli şəraitdə qiymətləndirilib. Buna görə bu saylar müstəqil hadisələrin sayını göstərmir.

Ən böyük itki qapı döyülməsindədir. `knock` həddi ilə düzgün cavablar təmiz səsdə 30/39, 0 dB-də 4/39 oldu. Əlavə həddi olmayan `blend` üç səs-küy səviyyəsində 47 döyülmə nümunəsini tapdı, `knock` isə 29-nu. Həmin şəraitlərdə `blend` cəmi 4 əlavə yanlış bildiriş verdi (53 və 49). Təmiz səsdə fərq 14-dür (38 və 24). Səs-küylü otaqda qapı döyülməsini tutmaq prioritetdirsə, `blend` güclü alternativdir. Qaydalar səs-küy səviyyəsinə görə avtomatik dəyişdirilməyib.

## Modellər eyni səslərdə necə nəticə göstərdi?

Hər sütunda beş sinfin F1 göstəricilərinin orta qiyməti verilib. Son sütun üç səs-küy səviyyəsinə eyni çəki verir. Təmiz və yalnız fon klipləri bu ortalamaya daxil edilməyib.

| Model və ya qayda | Təmiz | 20 dB | 10 dB | 0 dB | Üç səs-küy səviyyəsinin ortası |
|---|---:|---:|---:|---:|---:|
| C0 CNN, seed 42 | 75,86% | 70,45% | 65,55% | 49,33% | 61,78% |
| D0, seed 42 | 80,89% | 77,84% | 71,83% | 58,52% | 69,40% |
| D1, seed 42 | 78,54% | 76,85% | 73,75% | 58,23% | 69,61% |
| D0 ensemble | 81,53% | 78,00% | 70,95% | **59,39%** | 69,45% |
| D1 ensemble | 82,94% | 78,84% | 74,16% | 55,84% | 69,62% |
| blend | 83,53% | **78,88%** | **74,66%** | 56,57% | **70,04%** |
| knock | 85,11% | 75,38% | 70,34% | 55,82% | 67,18% |
| free | **87,73%** | 78,08% | 70,90% | 56,39% | 68,45% |

**CNN ilə eyni seed üzrə müqayisə.** W2-nin düzəldilmiş C0 nəticələrindən yalnız 42 nömrəli seed istifadə olunub. 0 dB-də D0 eyni seed üzrə C0-ı 9,19 faiz bəndi qabaqlayıb. C0-ın 75,86%-i bir seed-ə aiddir. Əvvəlki hesabatda göstərilən 70,64% üç təlimin ortasıdır. [Birbaşa müqayisə](./robust_val_215/paired_seed42.csv)

**Təlimlərarası dəyişkənlik.** D0 və D1 üçün 17, 42, 2026 seed-lərinin təmiz Macro-F1 ortası yuvarlaqlaşdırıldıqda hər ikisində 80,75%-dir. Seçmə standart sapma D0 üçün 0,47, D1 üçün 2,13 faiz bəndidir. Ensemble hər klip üzrə üç ehtimal vektorunu ortalayıb bir qərar verir. Buna görə ensemble nəticəsi üç F1 balının ortasından fərqlənə bilər. [Seed statistikası](./analysis/seed_statistics.csv)

## Fon səsləri və bildirişlər

34 tək fon klipinin ümumi müddəti 481,985 saniyədir. `knock` və `free` eyni iki mətbəx səsini qapı zəngi kimi tanıyıb. Hər ikisində 2/34 yanlış qərar alınıb. C0 üçün nəticə 7/34, D0 seed 42 üçün 3/34-dür.

| Fon | Klip | knock yanlış | free yanlış |
|---|---:|---:|---:|
| Ventilyator | 6 | 0 | 0 |
| Mətbəx | 13 | 2 | 2 |
| Küçə | 8 | 0 | 0 |
| TV və danışıq | 7 | 0 | 0 |

Dinləmə üçün ilk iki ID `noise_fsd_94198` və `noise_fsd_94202`-dir. Saatlıq hesab 2 × 3600 / 481,985 ≈ **14,94** edir. Cəmi səkkiz dəqiqəlik fon əsasında alınan bu nisbət saatın real istifadə zamanı nə qədər titrəyəcəyini göstərmir. Təkrar bildirişlərə qoyulan fasilə, axın gecikməsi və cihazın fəaliyyəti ayrıca ölçülməlidir.

Komandanın daxili hədəfləri hər hədəf sinfi üzrə ən azı 85% hadisə aşkarlamaq və saatda ən çox iki yanlış bildiriş almaqdır. Hazırkı klip sınağı bu hədəflərə çatıldığını göstərmir. Təmiz `knock` üçün bütün hədəflər üzrə 124/145 = 85,52% olsa da, döyülmədə 76,92%, zəngdə 74,19% alınıb. `event_recall` burada düzgün sinif seçilən hədəf kliplərinin payıdır. Yanlış bildiriş sayı `other` sinfindən hər hansı hədəfə keçən klipləri əhatə edir. İki hədəf sinfinin qarışması matrisi ayrıca dəyişir.

## Təcrübənin quruluşu

- Təlimdə 3 842, validation-da 687 klip var. Hər şəraitdə 542 digər səs, 39 döyülmə, 31 zəng, 21 siqnal və 54 ağlama nümunəsi qiymətləndirilib.
- D0 (iş 171) dondurulmuş YAMNet-in hər real parça üçün çıxardığı 1 024 qiyməti zaman üzrə ortalayır. D1 (iş 214) həmin ortalamaya hər ölçünün maksimumunu əlavə edir. D1 başlığı 2 048 → 256 → 5 ölçülüdür. **Bu arxivdə D1 adı MeanMaxMLP üçündür.** İlkin plandakı təlimə səs-küy əlavə etmək ayrıca təcrübədir. İş 215-də səs-küy yalnız validation səslərinə əlavə edilib.
- D1 üçün Adam, öyrənmə sürəti 0,001, batch 32, dropout 0,3 və sinif çəkili cross-entropy istifadə olunub. Maksimum 30 epoch təyin edilib. Validation Macro-F1 beş epoch yaxşılaşmadıqda təlim dayandırılıb. Seed 17, 42, 2026 üçün seçilmiş epoch-lar müvafiq olaraq 8, 9, 13-dür.
- `blend` ehtimalları 10% D0 və 90% D1 çəkisi ilə birləşdirir. `knock` yalnız ən yüksək ehtimal döyülməyə aiddirsə və 0,70-dən aşağıdırsa qərarı `other` edir. `free` əlavə olaraq siqnal üçün 0,80 və ağlama üçün 0,75 həddi qoyur. İkinci ən yüksək sinfə keçid yoxdur. CSV-də son qərar `pred_id`, həddən əvvəlki ehtimallar `p_*` sütunlarındadır.
- Təmiz validation-da 314 171 parametr kombinasiyası nəzərdən keçirilib. Eyni məlumatda seçim və hesablama ən yüksək göstəricini nikbin edə bilər. 523 mənbə qrupu üzrə beş hissəli yoxlama üç dəfə təkrarlanıb. Hədlər və çəkilər hər dəfə dörd hissədə seçilib. Qalan hissədə alınan orta Macro-F1 `knock` üçün 84,01%, `free` üçün 85,26%-dir. Bu yoxlama yalnız qərar qaydasını yenidən seçir. Model çəkiləri sabitdir.
- İş 215-də 687 təmiz klip, hərəsi 687 klip olan üç qarışıq və 34 tək fon nümunəsi istifadə olunub. SNR siqnal gücünün səs-küyə nisbətidir. 0 dB-də iki güc eynidir. 2 782 sətirdəki ID-lər və qarışıqlar W2-nin düzəldilmiş validation siyahısı ilə uyğunlaşdırılıb. Hədlər dəyişdirilməyib. Heç bir model yenidən öyrədilməyib.

## Nəticələri yoxlamaq

Reponun kök qovluğunda Python 3.10 və ya daha yeni versiya ilə aşağıdakı əmri işlət. Səs faylları, GPU və əlavə paket tələb olunmur.

```bash
python runs/w3/verify_val.py
```

Skript 12 variant üzrə 33 384 proqnozu, 60 nəticə sətrini, ID-ləri, ehtimal ortalarını, qərar qaydalarını və arxivdəki faylların SHA-256 dəyərlərini yoxlayır. Nəticələri yeni qovluğa yazmaq üçün `--export w3_audit` əlavə et. Bu əməliyyat saxlanmış ehtimallardan başlayır. Model çəkilərindən təkrar inferens üçün serverdəki altı `best.pt`, YAMNet və validation WAV-ları lazımdır.

| Fayl və ya qovluq | Məzmun |
|---|---|
| [D0](../d0/full-37be1043a54b6109/) · [D1](../d1/full-37be1043a54b6109/) | Hər seed üçün proqnozlar, parametrlər və nəticələr |
| [D1 təlim kodu](../../src/models/train_d1.py) · [Slurm skripti](../../slurm/train_d1.sh) | İş 214-də istifadə olunan versiyalar |
| [Təmiz validation seçimi](./selection_171_214/) | Hədlər, qrup yoxlaması, əvvəlki HTML hesabat və D0/D1 ehtimalları |
| [Səs-küy sınağı](./robust_val_215/) | Hər variantın proqnozları, 2 782 sətirlik manifest və müqayisələr |
| [Sinif üzrə nəticələr](./analysis/per_class.csv) · [Qarışıqlıq matrisləri](./analysis/confusion.csv) | Precision, recall, F1, TP, FP, FN və siniflərarası səhvlər |
| [Qərarı dəyişən kliplər](./analysis/changed_knock_free.csv) · [Mühitlər](./analysis/environments.csv) | Eyni kliplərdə qayda fərqləri və fon təhlili |
| [Təlim tarixçəsi](./analysis/d1_epochs.csv) · [Arxiv izləri](./robust_val_215/source_archives.json) | Epoch statistikası və mənbə faylların SHA-256 dəyərləri |

### Serverdə istifadə edilmiş versiyalar

D1 skripti Team 13 serverində `homesound_w3_296c877` qovluğundakı `full-37be1043a54b6109` keşini gözləyir. Çıxış qovluğundakı `171` ilkin D0 işinin nömrəsidir. D1 işinin nömrəsi 214-dür. `python src/models/train_d1.py --check` CPU yoxlaması aparır. Slurm skripti iş qovluğunda `train_d1.py` ilə yanaşı işləmək üçün yazılıb. `--submit` bu iki faylı özü hazırlayır.

İş 215-in sabit girişləri [protokolda](./robust_val_215/protocol.json) göstərilib. Serverdə istifadə olunmuş W3 versiyası `296c877`, C0 proqnozları və qiymətləndirmə skriptinin mənbəyi W2 `b433c36`-dır. [Qiymətləndirmə skriptinin surəti](./robust_val_215/reproduce/score_robust.py) orijinal halında saxlanılıb. W3 branch-indəki köhnə ümumi manifestdən fərqli olaraq bu qovluqdakı `robust_val.csv` 34 fon klipi olan versiyadır. Bu dəyişiklik ümumi manifestləri yeniləmir.

```bash
python runs/w3/robust_val_215/reproduce/build_zip.py
python W3_Noise_Val.zip --help
```

Birinci əmr yeni ZIP yaradır, ikinci əmr seçimləri göstərir. Heç biri GPU işi başlatmır. `--check` və `--status` Team 13 serverində işləyir. Səs yazıları, model çəkiləri və giriş məlumatları repoya daxil edilməyib.
