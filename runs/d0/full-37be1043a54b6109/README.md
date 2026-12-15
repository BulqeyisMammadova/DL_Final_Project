# HomeSound · D0 modelinin validation nəticələri

D0 modeli 687 səs üzərində üç təlimin ortalamasına görə **80,75% Macro-F1** və **90,54% accuracy** göstərib. Hər üç təlimdə səhv tanınan 44 klipin 32-si `other` sinfinə aiddir. Ən çox təkrarlanan səhv qapı döyülməsi ilə bağlıdır. D0 hər üç təlimdə 13 başqa səsi qapı döyülməsi kimi tanıyıb.

[44 klipin cədvəlinə bax](./HomeSound_D0_44.csv) · [Dinləmə səhifəsini açıb endir](./HomeSound_D0_44.html)

## Dinləməyə haradan başlayaq?

İlk 11 klipi dinləmək təxminən **1 dəqiqə 48 saniyə** çəkir. B0, C0 və D0 bu kliplərin hamısında yanılıb. Siyahıda 5 qapı zəngi, 3 qapı döyülməsi, 1 körpə ağlaması və `other` sinfindən 2 klip var.

1. Yuxarıdakı HTML keçidini aç. GitHub-da **Download raw file** düyməsi ilə faylı endir və brauzerdə aç.
2. **WAV qovluğunu seç** düyməsi ilə layihədəki `data/processed/wav16k` qovluğunu göstər. Səslər kompüterdə oxunur. Yerli nüsxə çatışmırsa, səhifənin JupyterLab bölməsində seçilmiş klipləri dinləmək üçün kod var.
3. Əvvəlcə eşitdiyin səsi və hadisənin vaxtını yaz. Sonra **Etiketi və proqnozları göstər** düyməsinə bas. İş bitdikdə qeydləri CSV kimi saxla.

| CSV-də prioritet | Klip sayı | Nəyə baxırıq? |
| --- | ---: | --- |
| 1 | 11 | B0, C0 və D0 üzrə yeddi proqnozun hamısı səhvdir. Hadisə aydın eşidilirmi? |
| 2 | 9 | B0 və C0 hər dəfə düzgün cavab verib. D0 hansı səsləri hədəf hadisə ilə qarışdırır? |
| 3 | 24 | B0 və C0 nəticələri qarışıqdır. Hansı hallarda modellərin cavabları fərqlənir? |

**44** yalnız hər üç D0 təlimində səhv tanınan fərqli kliplərin sayıdır. Bunlardan 41-də D0 üç dəfə eyni cavabı verib. Digər 3 klipdə səhv cavablar fərqlənib. Dinləmə qeydləri ayrıca saxlanır. Təkrarlanan səhv təkbaşına etiketi dəyişmək üçün əsas vermir.

## Eyni 687 klip üzrə müqayisə

| Model | Təlim sayı | Macro-F1 | Accuracy |
| --- | ---: | ---: | ---: |
| B0 · MFCC və logistik reqressiya | 1 | 64,60% | 87,77% |
| C0 · Sinif çəkili CNN | 3 | 70,64% | 84,72% |
| D0 · Dondurulmuş YAMNet, maskalı orta və MLP | 3 | **80,75%** | **90,54%** |

Hər modelin öz təlim parametrləri var. C0 və D0 üçün nəticələr üç təlimin bərabər çəkili ortasıdır. B0 bir dəfə öyrədilib. Bu müqayisə yalnız validation bölgüsünü əhatə edir. Test nəticələri daxil edilməyib.

| D0 seed | Ən yaxşı epoch | Macro-F1 | Accuracy |
| ---: | ---: | ---: | ---: |
| 17 | 6 | 80,23% | 90,68% |
| 42 | 6 | 80,89% | 90,10% |
| 2026 | 2 | 81,13% | 90,83% |

Hər təlimdə ən yüksək validation Macro-F1 göstərən epoch seçilib. Macro-F1 üzrə nümunə standart sapması 0,47 faiz bəndidir.

## Siniflər üzrə nəticələr

| Manifestdəki sinif | Validation klipləri | D0 precision | D0 recall | D0 F1 | Hər üç təlimdə səhv |
| --- | ---: | ---: | ---: | ---: | ---: |
| Digər | 542 | 97,25% | 91,27% | 94,16% | 32 |
| Qapı döyülməsi | 39 | 61,28% | 86,32% | 71,48% | 4 |
| Qapı zəngi | 31 | 68,37% | 74,19% | 71,15% | 6 |
| Siqnal | 21 | 66,07% | 92,06% | 76,87% | 0 |
| Körpə ağlaması | 54 | 85,67% | 95,06% | 90,08% | 2 |

Qapı zənginin aşkarlanma faizi ən aşağıdır. Qapı döyülməsində isə yanlış bildiriş riski daha çox diqqət tələb edir. Siqnal sətrindəki sıfır bütün təlimlərdə eyni siqnalın qaçırılmadığını göstərir. Ayrı-ayrı təlimlərdə siqnalla bağlı səhvlər olub.

## Təcrübə və mənbələr

- Team 13 · W3 · Slurm işi 171 · `5class-v1` · 3 842 təlim səsi · 687 validation səsi.
- Təlimin yerli Git versiyası `296c877`. [D0 təlim skripti](../../../src/models/train_d0.py) və [manifest](../../../manifest/data_manifest.csv) həmin versiya ilə eynidir.
- [B0 proqnozları](../../baseline/B0_mfcc_logreg/predictions_val.csv) və [C0 nəticələri](https://github.com/BulqeyisMammadova/DL_Final_Project/tree/c18ab659e0747e21b00ee9257d5d32ee2ce235d8/runs/cnn) klip identifikatoru və həqiqi sinif üzrə tutuşdurulub.
- CSV-də `source_hint_az` ilkin mənbə təsvirini, `manifest_label` layihənin sinfini göstərir. Təsvirlər [ESC-50](https://github.com/karolpiczak/ESC-50/blob/master/meta/esc50.csv), [FSD50K](https://huggingface.co/datasets/Fhrozen/FSD50k/blob/main/labels/dev.csv) və manifest əsasında verilib. Yeni dinləmə üçün `heard_label` və `review_note` sütunları boş saxlanıb.

## Job 171 · Təlim faylları

[İnteraktiv hesabat](./HomeSound_D0.html) · [Epoch üzrə loss və metriklər](./epochs.csv) · [Siniflər üzrə TP, FP və FN](./per_seed_class.csv) · [Bütün səhvlər](./validation_errors.csv)

| Seed | 687 validation klipi | Matris | Epoch tarixçəsi | Parametrlər |
| ---: | --- | --- | --- | --- |
| 17 | [Proqnozlar](./seed-17-a6b69b4e2e/predictions_val.csv) | [Matris](./seed-17-a6b69b4e2e/confusion_matrix.csv) | [Metriklər](./seed-17-a6b69b4e2e/metrics.json) | [Konfiqurasiya](./seed-17-a6b69b4e2e/config.json) |
| 42 | [Proqnozlar](./seed-42-a418f54854/predictions_val.csv) | [Matris](./seed-42-a418f54854/confusion_matrix.csv) | [Metriklər](./seed-42-a418f54854/metrics.json) | [Konfiqurasiya](./seed-42-a418f54854/config.json) |
| 2026 | [Proqnozlar](./seed-2026-f27c558de6/predictions_val.csv) | [Matris](./seed-2026-f27c558de6/confusion_matrix.csv) | [Metriklər](./seed-2026-f27c558de6/metrics.json) | [Konfiqurasiya](./seed-2026-f27c558de6/config.json) |
