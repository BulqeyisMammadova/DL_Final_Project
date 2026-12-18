# D0 · Beş sinif üzrə validation statistikası

3 842 təlim klipi və 687 validation klipi · Slurm 171 · 5class-v1

| Seed | Ən yaxşı epoch | Düzgün | Səhv | Macro-F1 | Accuracy |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 17 | 6 | 623 | 64 | 80,23% | 90,68% |
| 42 | 6 | 619 | 68 | 80,89% | 90,10% |
| 2026 | 2 | 624 | 63 | 81,13% | 90,83% |
| **Orta** | | | | **80,75%** | **90,54%** |

[İnteraktiv hesabatı endir](./D0_stats.html) · [B0, C0 və D0 müqayisəsi](./comparison.csv) · [Üç təlimdə səhv tanınan 44 klip](../HomeSound_D0_44.csv)

HTML faylını GitHub-da **Download raw file** düyməsi ilə endirib brauzerdə aç. Seed seçəndə hər sinif üzrə düzgün tanınan (TP), səhvən həmin sinfə aid edilən (FP) və qaçırılan (FN) səslərin sayını görəcəksən.

## Nəticələrin mənbəyi

- **Seed 17** üçün [qarışıqlıq matrisi](./confusion_matrix_seed17.csv) təlim hesabatından götürülüb.
- **Seed 42 və 2026** üçün TP, FP və FN sayları hesabatdan hesablanıb. Hər sinifdəki klip sayı, üç təlim üzrə orta precision, recall və F1, seed üzrə accuracy və Macro-F1 nəzərə alınıb. Göstəricilər 0,01 faiz bəndinə yuvarlaqlaşdırıldığı üçün hesablamada ±0,005 faiz bəndi qəbul edilib. Bütün şərtlərə yalnız bir tam ədəd kombinasiyası uyğun gəlir. [Yoxlama kodu](./verify_counts.py) yalnız Python standart kitabxanasından istifadə edir.
- [Siniflər və seed-lər üzrə cədvəl](./per_seed_class.csv) hər sətirdə mənbəni göstərir. [Siniflər üzrə orta və standart sapma](./per_class.csv), [təlimlərin xülasəsi](./seeds.csv) və [JSON nəticələri](./validation_summary.json) bu saylara əsaslanır. Standart sapma üçün məxrəc n − 1 götürülüb.
- [17](./config_seed17.json), [42](./config_seed42.json) və [2026](./config_seed2026.json) üçün parametrlər təlim kodundan və icra qeydlərindən bərpa edilib. Hesablanmış parametr identifikatorları müvafiq təlim qovluqlarının adları ilə üst-üstə düşür. Kod versiyası və maksimum epoch sayı bu identifikatorun hesabına daxil edilmir.

Bu xülasədən ayrı-ayrı kliplərin ehtimallarını, seed 42 və 2026 üçün tam matrisləri və epoch üzrə loss tarixçəsini müəyyən etmək olmur. Bunlar üçün orijinal təlim faylları lazımdır. Test bölgüsü istifadə edilməyib.
