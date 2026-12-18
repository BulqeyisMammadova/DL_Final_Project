# HomeSound • W4 və W5 üzrə yoxlama hesabatı

18 dekabr 2026 · Lokal Windows sınağı və ayrıca Linux konteyneri

**Nəticə.** W3 Free rəsmi test modelidir. A0 səs-küydə daha yüksək macro-F1 göstərdi. Təmiz səsdə A0 daha 14 hədəfi tapdı, eyni zamanda 24 əlavə yanlış bildiriş verdi. Balans+Fon üçün təmiz validation dəqiqliyi 94,32%-dir. Fiziki cihazda bu göstərici ölçülməyib. Təlim keçirilmədi, model seçimi və hədlər dəyişdirilmədi.

## Rəsmi test və A0

[Model-training nəticələri, 9b6a386](https://github.com/BulqeyisMammadova/DL_Final_Project/blob/9b6a386688455d60834cd8598e7e985030cdc112/runs/final/README.md) və [protokol](https://github.com/BulqeyisMammadova/DL_Final_Project/blob/9b6a386688455d60834cd8598e7e985030cdc112/runs/final/protocol.json) Slurm 241 işinə aiddir. Free üçün testdən əvvəl sabitlənmiş D0 və D1 payları 10% və 90%-dir. A0 üç attention modelinin ehtimallarını ortalayır. Ən yüksək orta ehtimalı olan sinif seçilir.

[Audit skripti](../tools/verify_final_w45.py) manifesti, sinif xəritəsini, qərar qaydalarını və 16 nəticə faylının SHA-256 dəyərlərini yoxladı. Beş model variantı üzrə 4 623 sətirdən cəmi 23 115 proqnoz və 25 yekun nəticə təsdiqləndi. Hər təmiz klipin üç səs-küylü variantı da var. Hesablama saxlanmış ehtimallara əsaslanır. Audio və checkpoint-lərdən təkrar inference aparılmadı.

| Təmiz test | Düzgün / 1 124 | Dəqiqlik | Macro-F1 | Düzgün hədəf / 213 | Hədəflərin aşkarlanması | Yanlış / 911 fon |
|---|---:|---:|---:|---:|---:|---:|
| W3 Free | 1 041 | 92,62% | 80,3% | 164 | 77,0% | 34 |
| A0 ensemble | 1 031 | 91,73% | 79,0% | 178 | 83,6% | 58 |

| Macro-F1 | 20 dB | 10 dB | 0 dB |
|---|---:|---:|---:|
| W3 Free | 75,3% | 66,9% | 50,0% |
| A0 ensemble | 77,1% | 68,3% | 56,3% |

A0 üçün 17, 42 və 2026 başlanğıc dəyərlərində təmiz macro-F1 müvafiq olaraq 78,2%, 78,0% və 76,3% oldu. Yalnız fon səsi olan 127 klipdə həm Free, həm də A0 ensemble iki yanlış bildiriş verdi. Bu, saatda 4,08 yanlış bildirişə uyğundur. [Yoxlama nəticələri](../runs/w45/official-test-audit.json)

## Balans+Fon və canlı profil

[Slurm 243 nəticələri](../hardware/balans_fon/report/comparison.csv) üzrə təmiz validation-da 687 klipdən 648-i düzgün təsnif olunub. Macro-F1 87,28% olub. 145 hədəfdən 120-si aşkarlanıb. 0,969 saat fonda 14 yanlış bildiriş qeydə alınıb. **82,76% aşkarlama və saatda 14,45 yanlış bildiriş** layihənin ən azı 85% və saatda ən çox 2 yanlış bildiriş hədəflərinə çatmır. Bu ölçmə tam kliplərə və validation hədlərinə aiddir.

Canlı profil qapı döyülməsində 2,5 saniyə ərzində ən azı üç zərbə və iki model qərarı tələb edir. Döyülmə həddi 50%, zəng 90%, alarm 85%, körpə ağlaması 90%-dir. Hər sinif üzrə fasilə 5 saniyədir. `other` bildiriş yaratmır. Eyni hadisənin təkrar qəbulu, fasilənin 4,999 və 5,000 saniyə sərhədləri, yeni sessiyada köhnə paketlərin və gecikmiş hadisələrin rəddi sınaqdan keçdi.

## CPU ölçməsi

[Ölçmə skripti](../tools/benchmark_w45.py) və [xam göstəricilər](../runs/w45/cpu.json) eyni PC-də əldə olunub. Prosessor AMD64 Family 25 Model 68, 16 məntiqi nüvədir. Girişlər sünidir. Ölçmələr fiziki ötürmə vaxtını əhatə etmir.

| Emal | Öyrədilən parametr | Təkrar | Median | p95 |
|---|---:|---:|---:|---:|
| Chrome worker, Balans+Fon | — | 60 | 31,3 ms | 37,2 ms |
| MeanMLP | 263 685 | 500 | 0,1264 ms | 0,1510 ms |
| AttentionMLP | 526 342 | 500 | 0,2704 ms | 0,3107 ms |

- Chrome Headless Shell 141.0.7390.37-də 10 isinmə addımından sonra eyni 15 600 nümunəlik PCM16 giriş işlədildi. Hər addımda bir yeni embedding və sürüşən üç hissə üzrə təsnifat aparılır. Model 16 033 596 baytdır. Gzip ilə 14 966 334 baytdır.
- Ayrı test brauzerinin bütün prosesləri üçün pik RSS cəmi 607 948 800 bayt, təxminən 579,8 MiB oldu. Təxminən 20 ms intervalla yüklənmə də daxil olmaqla ölçüldü. Ortaq yaddaş təkrar sayıla bilər.
- İki başlıq üçün PyTorch 2.15.0+cpu, bir axın, seed 42, eyni [1, 12, 1024] giriş, doqquz etibarlı hissə və 50 isinmə addımı istifadə edildi. Ölçmə sırası növbələndi. Çəkilər yalnız vaxt ölçmək üçün təsadüfi yaradıldı. Attention başlığının median vaxtı Mean ilə müqayisədə təxminən 2,14 dəfə çoxdur.

## W2 faylları

Bu inventar yerli komanda qovluğuna aiddir. C0 faylları hardware branch-inə daxil edilməyib.

| Material | Lokal yol və vəziyyət |
|---|---|
| B0 | `runs/baseline/B0_mfcc_logreg/model.joblib`, `metrics.json`, `robust_val.csv`, `robust_test.csv` və `predictions_robust_test.csv` mövcuddur. Parametrlər üçün `src/baseline/train_baseline.py` və nəticə metadatasına bax. B0 qovluğunda ayrıca config və təlim jurnalı tapılmadı. |
| C0 konfiqurasiya və jurnal | `runs/cnn/C0_weighted_seed42/config.json` və eyni yerdə `history.csv` mövcuddur. |
| C0 nəticələri | Həmin qovluqda `summary.json`, `predictions_val.csv`, `predictions_robust_val.csv`, `robust_val.csv`, `robust_val.json` və `threshold_comparison.csv` var. Seçim üçün `runs/cnn/class_weight_comparison.csv` və `runs/cnn/seed_comparison.csv` var. |
| C0 checkpoint | `src/models/train_cnn.py` hər təlim qovluğunda `best.pt` və `last.pt` yazır. Altı lokal C0 qovluğunda bu fayllar yoxdur. |
| Slurm | `slurm/train_cnn.sh` və `slurm/train_cnn_experiment.sh` çıxışı `slurm/%x-%j.out` yoluna yazır. Lokal .out faylı tapılmadı. |

Model-training və hardware branch-lərinin yoxlanmış versiyalarında C0 və A0 checkpoint-ləri tapılmadı. Slurm 241 protokolunda A0 çəkilərinin SHA-256 dəyərləri var. Başlıqların sürət ölçməsi üçün həmin çəkilər tələb olunmur.

## Sınaqların əhatəsi

Aşağıdakı Windows və Linux sayları əlavə W3 və W4 sınaqları olan lokal iş qovluğuna aiddir. GitHub Actions bu branch-də mövcud olan tests/ və hardware/ sınaqlarını işlədir. Expo ayrıca lokal sınaqdan keçib.

### Bark-a keçiddən əvvəlki sınaqlar

Buradakı saylar və brauzer nəticələri əvvəlki versiyaya aiddir. V3.4.3-də Bark vasitəsilə cihazlara çatdırılma ayrıca yoxlanmalıdır.

| Əmr və ya yoxlama | Nəticə |
|---|---|
| `python -m pytest tests hardware -q -rs` | Windows-da 137 test və 43 alt yoxlama keçdi. Linux CPU konteynerində 134 test və 43 alt yoxlama keçdi. İri model tələb edən 3 əvvəlki test buraxıldı. |
| `python -m ruff check --select E9,F63,F7,F82 src tests hardware tools` | Keçdi. Yeni fayllar üçün tam Ruff yoxlaması, əvvəlki W4 lint, YAML və Git fərqində boşluq yoxlaması da keçdi. |
| `node hardware/test_threshold.cjs` və `node hardware/test_knock.cjs` | Hədlər, əks-səda, təkrar qərarlar və vaxt pəncərəsi yoxlandı. |
| `python hardware/air_qa/check.py` | Windows və Linux-da şifrələnmiş paket, təkrar, səhv mənbə, IP dəyişikliyi, yeni açar və yenidən başlama sınaqları keçdi. |
| `docker build -t homesound-bridge:w45-local .` və `docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=8m --cap-drop ALL homesound-bridge:w45-local --smoke` | HTTP → MQTT → HTTP → təsdiq keçdi. Hadisə təkrarlanmadı. |
| `node --test docs/ui/homesound/expo-go/receiver.test.mjs` | 5 test keçdi. Expo səhifəsinin hazırlanması ayrıca iş qovluğunda yoxlandı. |
| Brauzer sınaqları | Profil, simvollar, o vaxtkı bildiriş xidmətinin lokal əvəzedicisi və audio yolu üzrə 4 ssenari, həmçinin Wi-Fi seçim testi keçdi. 160 korlanmış paket hadisə yaratmadı. CC0 zəng nümunəsi simulyasiya olunmuş UDP-dən həqiqi worker və lokal MQTT ilə brauzerə çatdı. |
| `python hardware/check_browser.py hardware/balans_fon checkpoints/yamnet.h5` | 8 pəncərədə Python və JavaScript qərarları uyğun gəldi. Ehtimal fərqi ən çox 0,00000053 oldu. |
| Nəticə skriptləri | `hardware/balans_fon/verify.py` üzrə 243-cü iş, `runs/w3/verify_val.py` üzrə 33 384 validation proqnozu və `tools/verify_final_w45.py` üzrə 23 115 rəsmi test proqnozu təsdiqləndi. |

[Quraşdırma, tam əmrlər və ölçmə qaydası](deployment.md) · [Cihaz sınaqları üçün boş cədvəl](demo.md)

## Açıq qalan işlər

`hardware/BASLA.cmd` faylları və panelin daxili yoxlaması keçdi. Aktiv nümayişə müdaxilə etməmək üçün ikinci nüsxə başladılmadı.

Fiziki paket itkisi, audio gecikməsi, Safari ön planda, Bark → iPhone → HONOR Watch 4 çatdırılması, kilidli ekran, bildiriş icazəsi, vibrasiya və Android-də real MQTT yolu açıq qalır. Server cavabı çatdırılmanı təsdiq etmir. Əvvəlki Android mock nəticələri ayrıca saxlanıb. Cihaz ölçüləri boşdur.
