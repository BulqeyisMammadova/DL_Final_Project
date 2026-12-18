# HomeSound · Yekun test · Slurm 241

18 dekabr 2026 · [Free qərarı](../../configs/final_model.json) · [25 nəticə sətri](summary.csv) · [Protokol və SHA-256](protocol.json) · [Test manifesti](../../manifest/robust_test.csv)

Yekun model **W3 Free** olaraq testdən əvvəl [4c8d67d](https://github.com/BulqeyisMammadova/DL_Final_Project/commit/4c8d67dc4bfab333885b699ffdb4f26500fa6af2) commitində sabitlənib. A0 müqayisə üçün saxlanılıb. Test nəticələrinə görə model, seed və hədlər dəyişdirilməyib.

## Nəticələr

1 124 təmiz klipin hər biri 20, 10 və 0 dB-də də qiymətləndirilib. Əlavə 127 klipdə yalnız fon səsi var. Beləliklə, 4 623 sətirdə eyni səslərin müxtəlif şəraitdəki variantları da sayılır. Qarışıq hazırlanarkən əvvəlki tənzimləmədə istifadə olunmuş 30 fon klipi kənarlaşdırılıb.

| Şərait | Model | Düzgün / 1 124 | Accuracy | Macro-F1 | Düzgün hədəf / 213 | Yanlış bildiriş / 911 fon |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Təmiz | W3 Free | 1 041 | 92,62% | 80,3% | 164 | 34 |
| Təmiz | A0 ensemble | 1 031 | 91,73% | 79,0% | 178 | 58 |
| 20 dB | W3 Free | 1 017 | 90,48% | 75,3% | 137 | 31 |
| 20 dB | A0 ensemble | 1 027 | 91,37% | 77,1% | 157 | 41 |
| 10 dB | W3 Free | 986 | 87,72% | 66,9% | 99 | 24 |
| 10 dB | A0 ensemble | 996 | 88,61% | 68,3% | 111 | 26 |
| 0 dB | W3 Free | 943 | 83,90% | 50,0% | 52 | 20 |
| 0 dB | A0 ensemble | 964 | 85,77% | 56,3% | 69 | 16 |

Təmiz kliplərin 911-i `other` sinfinə aiddir. Bu səbəbdən ümumi dəqiqliklə yanaşı dörd hədəf sinfin tanınmasına da baxmaq vacibdir. Free təmiz fonda 24 yanlış bildirişin qarşısını aldı, A0 isə 14 əlavə hədəfi düzgün tanıdı. A0 hər üç səs-küy səviyyəsində daha yüksək Macro-F1 göstərdi.

| Təmiz səs | W3 Free | A0 ensemble |
| --- | ---: | ---: |
| Qapı döyülməsi | 73/90 | 81/90 |
| Qapı zəngi | 20/37 | 22/37 |
| Alarm | 23/31 | 25/31 |
| Körpə ağlaması | 48/55 | 50/55 |

Hər iki model ayrıca `noise_only` sınağında 127 klipdən 2-də səhv bildiriş verdi. Sınaq təxminən 0,49 saat davam edən fon səsini əhatə edir. Bu, klip üzrə hesablandıqda 4,08 yanlış bildiriş/saat edir. Bu göstərici və təmiz kliplərdə hədəflərin tanınma faizi (Free 77,0%, A0 83,6%) komandanın 2 yanlış bildiriş/saat və 85% hədəflərini ödəmir.

## Model və ölçmə qaydası

- [W3 Free](W3_Free/robust_test.json) üçün D0 və D1 başlıqlarının hər birində 17, 42 və 2026 seed-lərinin softmax ehtimalları ortalanır. D0 payı 10%, D1 payı 90%-dir. Qalib sinif öz həddinə çatmasa, qərar `other` olur.
- [A0 ensemble](A0_ensemble/robust_test.json) üç attention modelinin ehtimallarının ortası üzrə ən yüksək qiymətli sinfi seçir. Ayrı nəticələr [17](A0_seed17/robust_test.json), [42](A0_seed42/robust_test.json) və [2026](A0_seed2026/robust_test.json) üçün də saxlanılıb.
- Hər klip üçün bir qərar verilir. Nəticələr tam dəqiqlikli oflayn modellərə aiddir. V3.3 brauzer paketinin 14 bitlik çəkiləri, canlı qapı filtrləri, bildiriş təkrarı və [cihaz gecikməsi](../../docs/w4_device_test.md) bu sınağa daxil deyil.

## Saxlanmış proqnozlardan metriklərin təkrar hesablanması

Repo kökündə NumPy, pandas və scikit-learn olan Python mühitində aşağıdakı Bash əmrini işlətmək olar. Hər qovluqdakı `robust_test.csv` və `robust_test.json` yenidən yazılır. Free hədləri artıq `pred_id` sütununa tətbiq olunub.

```bash
for model in W3_Free A0_ensemble A0_seed17 A0_seed42 A0_seed2026
do
  python3 runs/w3/robust_val_215/reproduce/score_robust.py --manifest manifest/robust_test.csv --pred "runs/final/$model/predictions_robust_test.csv"
done
```
