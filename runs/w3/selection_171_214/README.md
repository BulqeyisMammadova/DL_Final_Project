# HomeSound · W3 · D0 və D1

D0 üçün 171-ci işin, D1 üçün 214-cü işin nəticələrindən istifadə etdik. Bütün göstəricilər 687 validation klipinə aiddir. Arxivə yekun test nümunəsi, səs yazısı, model çəkiləri və ya serverə giriş məlumatları daxil edilməyib.

## Tövsiyə

Səs-küylü validation sınağında əvvəlcə `knock` variantını yoxlamağı təklif edirəm. Hər klip üzrə 17, 42 və 2026 seed-lərinin sinif ehtimallarını model daxilində ortala. Hər sinif üçün D0 ehtimalının 10%-ni D1 ehtimalının 90%-i ilə topla. Ən böyük ehtimalı olan sinfi seç. Qapı döyülməsi birinci gəlirsə, amma birləşdirilmiş ehtimal 0,70-dən aşağıdırsa, qərarı “digər” et. Başqa siniflər üçün əlavə hədd yoxdur.

| Variant | Macro-F1 | Düzgün hədəf səsləri | Düzgün siqnal | Düzgün ağlama | Yanlış bildiriş |
|---|---:|---:|---:|---:|---:|
| D0, əlavə hədd olmadan | 81,53% | 127/145 | 20/21 | 51/54 | 45 |
| D1, əlavə hədd olmadan | 82,94% | 126/145 | 20/21 | 51/54 | 38 |
| D0 və D1 bərabər çəkidə | 82,39% | 125/145 | 19/21 | 51/54 | 37 |
| 10% D0 + 90% D1, əlavə hədd olmadan | 83,53% | 128/145 | 20/21 | 51/54 | 38 |
| knock | 85,11% | 124/145 | 20/21 | 51/54 | 24 |
| event85 | 86,73% | 124/145 | 18/21 | 51/54 | 22 |
| free | 87,73% | 121/145 | 18/21 | 50/54 | 13 |

Hər üç seçilmiş variantda D0 və D1 çəkiləri 10% və 90%-dir. `event85` üçün döyülmə həddi 0,55, siqnal həddi 0,80-dir. `free` üçün döyülmə həddi 0,70, siqnal həddi 0,80, ağlama həddi 0,75-dir. Bu üç variantda qapı zənginə əlavə hədd tətbiq olunmur.

D1 modelinin üç seed üzrə orta Macro-F1 göstəricisi 80,75%-dir. Ehtimalların ortası ilə qərar verdikdə D1 üçün 82,94% alındı. D0 üçün bu rəqəmlər 80,75% və 81,53%-dir. D1-də qapı zəngi üzrə F1 73,02%-dən 78,57%-ə yüksəldi. Model 31 real zəngdən əvvəl 23-nü, sonra 22-ni düzgün tanıdı. İrəliləyiş əsasən başqa siniflərə aid kliplərin zəng kimi səhv tanınma sayının 9-dan 3-ə düşməsi ilə bağlıdır.

## Nəticəni necə şərh etməli

- 145 hədəf səsi arasında düzgün sinif seçilən kliplərin payı `event_recall` göstəricisidir. Yanlış bildiriş 542 “digər” klipindən hədəf kimi tanınanların sayıdır. Bu nəticə saatlıq canlı performansı ölçmür.
- D1 çəkisi 0-dan 1-ə qədər 0,10 addımla yoxlanılıb. Hər hədəf üçün əlavə hədd 0 və ya 0,40-dan 0,95-ə qədər 0,05 addımla seçilib. Sıfır əlavə həddi söndürür. Hər ehtimal vektoru üçün maksimum tapılır, hədd ödənmədikdə qərar “digər” olur. İkinci yerdəki sinfə keçid yoxdur.
- `knock` yalnız döyülmə həddini sınaqdan keçirir. `event85` seçim zamanı hədəf səsləri üzrə ən az 85% şərti qoyur. `free` ümumi Macro-F1 göstəricisini ən yüksək edən variantı seçir. Ümumilikdə 11 × 13⁴ = 314 171 parametr kombinasiyası yoxlanılıb. Bəzi kombinasiyalar eyni qərarları verir.
- Hədlər və çəkilər eyni validation nümunələri üzərində seçildiyi üçün ən yüksək nəticə nikbin ola bilər. 523 ayrı `group_id` üzrə beş hissəli əlavə yoxlama aparılıb. Eyni qrupun klipləri bölünməyib. Hər dəfə dörd hissədə qayda seçilib, qalan hissədə proqnoz verilib. Hər təkrarda 687 proqnoz birləşdirilib, sonra üç təkrarın nəticələri ortalanıb.
- Bu qayda ilə Macro-F1 göstəriciləri `knock` üçün 84,01%, `event85` üçün 83,81%, `free` üçün 85,26% olub. Hədəf səsləri üzrə orta göstəricilər müvafiq olaraq 83,91%, 82,30% və 81,84%-dir. Qrup yoxlamasında çəkilər və hədlər hər hissədə yenidən seçilir. Bu rəqəmlər vahid sabit həddin müstəqil yoxlaması deyil. D0 və D1 checkpoint-lərinin seçimində bütün validation dəstindən əvvəlcədən istifadə edilib.
- Eyni qaydaları dəyişmədən səs-küylü validation səslərində müqayisə etmək üçün həmin səslərin öz proqnozları lazımdır. Yekun test komanda ilə ayrıca keçiriləcək.

## Təkrarlama

Arxivi ayrıca qovluğa çıxar. Python 3.10 və ya daha yeni versiya, həmçinin NumPy tələb olunur.

```bash
python compare_val.py
```

Skript yalnız arxivdəki məlumatları oxuyur. Yenidən icra `results` altındakı eyni adlı hesablama nəticələrini yeniləyir. GPU və internet tələb olunmur.

- `val_scores.csv` faylında 6 ehtimal vektoru, klip ID-si, həqiqi sinif, mənbə, qrup və üç bölgünün hissə nömrələri var. Sinif sırası 0 digər, 1 döyülmə, 2 zəng, 3 siqnal, 4 körpə ağlamasıdır.
- `inputs.json` faylında mənbə fayllarının SHA-256 dəyərləri, ilkin göstəricilər və bölgünün necə hazırlandığı saxlanılıb.
- `results/summary.json` bütün qərar qaydalarını, sinif göstəricilərini və qarışıqlıq matrislərini saxlayır. Sətir həqiqi sinfi, sütun qərarı göstərir.
- `results/comparison.csv` və `results/per_class.csv` nəticələri müqayisə etməyə imkan verir.
- `results/predictions_val_*.csv` fayllarında `pred_id` son qərardır. `p_*` sütunlarında hədd tətbiqindən əvvəlki ehtimallar var. Qiymətləndirmə zamanı əlavə qlobal hədd tətbiq etmə.
- `results/errors.csv` müqayisə olunan beş variantdan ən azı birinin səhv tanıdığı klipləri göstərir. `results/fold_rules.csv` və `results/grouped_checks.csv` qrup yoxlamasının nəticələridir.
