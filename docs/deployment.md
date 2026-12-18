# HomeSound V3.4.3 Bark • Quraşdırma və ölçmə

## Windows və yerli şəbəkə

Bu bölmə `hardware/` daxilindəki Balans+Fon versiyasına aiddir. Tələblər Python 3.11, Chrome və etibarlı yerli Wi-Fi şəbəkəsidir. V3.4.3 faylları artıq quraşdırılıbsa, yalnız ikinci əmri istifadə et. Aktiv nümayiş zamanı ikinci nüsxəni açma.

Repo kökündə PowerShell əmrləri

```powershell
py -3 hardware/import_release.py "$HOME\Downloads\HomeSound_Bark_90.zip"
.\hardware\BASLA.cmd
```

Arxivdə təsdiqlənmiş `results.html` varsa, qrafiklər yalnız kompüterdə “Nəticələr” düyməsindən açılır. Mövcud hesabatın üzərinə yazılmır. İmport proqramı `pc/app.html`, `pc/setup.html` və `pc/doorbell.wav` fayllarının SHA-256 dəyərlərini yoxlayır. V3.4–V3.4.3 buraxılışlarının tanınan köhnə panelini yeniləməzdən əvvəl onun yerli ehtiyat nüsxəsini saxlayır. Dəyişdirilmiş fayl tanınmırsa, onu repodan kənara köçür və importu yenidən başlat. Hazır arxiv, telefon linkləri, cütləşmə məlumatları, Bark cihaz açarı, yaddaş nüsxələri və ev səsləri təhvilə daxil edilməməlidir.

1. NodeMCU üçün 2.4 GHz tələb olunur. Əvvəldən cütləşdirilmiş lövhəyə enerji ver. Safari üçün PC və telefon eyni lokal şəbəkədə olmalıdır. İlk qoşulma üçün [ayrıca qayda](../hardware/README.md) var. Bu yoxlamalar firmware yazmır.
2. PC panelində düzgün Wi-Fi adapterini seç. Yerli animasiya üçün iPhone-da yeni sessiyanı Safari ilə aç və ekranı aktiv saxla. **MQTT-ni yoxla** vasitəsilə bağlantı cavabını yoxla. Sınaq hadisəsi tarixçəyə düşmür.
3. Lövhənin ünvanı görünəndə **Wi-Fi ilə başlat** seç. Səs kompüterdə Chrome worker-də təsnif edilir. Canlı profilin qaydaları [nəticə sənədində](w45-results.md) verilib. Bark üçün PC və iPhone internetə qoşulmalıdır. Safari bağlı qala bilər. Hər sessiyada **Bark bildirişləri** bölməsində razılıq ver və [bildiriş yoxlamasını](demo.md) apar.

| Əlaqə | Ünvan və port | Problem olanda |
|---|---|---|
| Lövhə → PC | UDP 4211 → 4210 | Eyni alt şəbəkəni, 2.4 GHz və müştəri izolyasiyasını yoxla. Təsdiqlənməyən paketdə cütləşmə və seçilmiş adapteri yoxla. |
| PC → Safari | Yerli IPv4, TCP 8765–8774, sonra sərbəst port | Ekrandakı cari portdan və sessiya linkindən istifadə et. Köhnə link yeni sessiya üçün yaramır. VPN və qonaq şəbəkəsi mane ola bilər. |
| İdarəetmə | 127.0.0.1, müvəqqəti TCP | Yalnız kompüterdə açılır. Bu ünvanı telefona göndərmə. |
| MQTT 3.1.1 | 127.0.0.1, müvəqqəti TCP | İki daxili müştəri, QoS 0, saxlanmayan hadisələr, `homesound/events`. Android ayrıca LAN brokeri tələb edir. |
| Bark | Yalnız razılıqla HTTPS POST `https://api.day.app/push` | Serverin sorğunu qəbul etməsi saatın titrəməsini göstərmir. İcazələri, Focus rejimini, saat yönləndirməsini və saatın qolda olmasını yoxla. |

Port məşğuldursa işləyən prosesi dayandırma. Kompüterin təhlükəsizlik divarını söndürmə. İctimai şəbəkəyə və internetə giriş açma. PC paneli köhnə model xətası verirsə, üç faylın eyni V3.4.3 buraxılışına aid olduğunu yoxla.

## İzolyasiya edilmiş backend

```powershell
docker build -t homesound-bridge:local .
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=8m --cap-drop ALL homesound-bridge:local --smoke
```

Python backend konteynerdə yalnız loopback üzərində idarəetmə və hadisə API-ləri açır. `--smoke` HTTP → MQTT → abunəçi → HTTP → təsdiq yolunu sınaqdan keçirir və təkrar çatdırılmanı yoxlayır. Parametrsiz rejimdə proses işlək qalır. Konteyner Chrome, mikrofon, UDP və Bark göndərişini işə salmır. Windows paneli üçün yuxarıdakı başladıcıdan istifadə et.

## CPU və testlərin təkrarı

Təmiz Python 3.11 mühitində Node.js 24 ilə işlət. CI əlavə model quraşdırmır. Üç kiçik D0 başlığı repodakı nəzarət cəmləri ilə yoxlanılır.

```powershell
python -m pip install -r requirements-ci.txt
python -m pip install torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu
python -m pytest tests hardware -q -rs
python hardware/air_qa/check.py
node hardware/test_threshold.cjs
node hardware/test_knock.cjs
python tools/benchmark_w45.py --heads-only --out runs/w45/heads-local.json
```

Tam brauzer sınaqları üçün üç təsdiqlənmiş lokal fayl lazımdır. Windows sınağında `CHROMIUM` ayrıca test brauzerinə işarə edir. Linux-da ekran görüntüsündəki qoşulma kodunu yoxlamaq üçün libzbar tələb olunur. Ssenarilər test profilləri, müvəqqəti portlar, CC0 zəng nümunəsi və Bark üçün lokal əvəzedici istifadə edir.

```powershell
python -m pip install playwright==1.56.0 zxing-cpp==2.3.0
python -m playwright install chromium --only-shell
$env:CHROMIUM = (Get-ChildItem "$env:LOCALAPPDATA\ms-playwright\chromium_headless_shell-1194" -Recurse -Filter headless_shell.exe).FullName
python tools/benchmark_w45.py --out runs/w45/cpu-local.json
python hardware/test_profiles_ui.py
python hardware/test_symbols_ui.py
python hardware/test_watch_path.py
python hardware/test_air_path.py
node hardware/wifi_test/check_picker.cjs hardware/pc/setup.html
```

Əlavə yoxlamalar üçün ayrıca fayllar tələb olunur.

- `python hardware/check_browser.py hardware/balans_fon checkpoints/yamnet.h5` rəsmi YAMNet, D0 çəkiləri və CC0 zəng faylı ilə Python və JavaScript qərarlarını müqayisə edir.
- `python hardware/balans_fon/verify.py <nəticə-arxivi> <yeni-qovluq> --package <təlim-arxivi>` 243-cü işin saxlanmış validation nəticələrini yoxlayır. İki arxivi repodan kənarda saxla.
- `python tools/verify_final_w45.py <runs/final-qovluğu> --rules <final_model.json> --out runs/w45/test-local.json` model-training branch-indəki protokolu, 25 yekun sətri, qərarları və A0 ortalamasını yenidən yoxlayır. Həmin branch-dən runs/final, configs/final_model.json və manifest/robust_test.csv fayllarını eyni qovluq quruluşunda saxla. Audio açılmır.
- Android cihaz testləri üçün ayrıca SDK, cihaz və icazələr lazımdır.

## Fiziki ötürməni necə ölçməli

- Eyni sessiyada hər düzgün paket üçün ardıcıllıq nömrəsi, lövhə vaxtı və PC-də monoton qəbul vaxtını saxla. PCM saxlamaq lazım deyil. Təkrar və gecikən paketləri ayrıca say. Yenidən qoşulmada yeni interval başlat. Sonradan gəlmiş paketləri itkidən çıx. İtki faizi 100 × çatışmayan nömrə sayı / gözlənən nömrə sayıdır.
- Hər paket 320 mono nümunə daşıyır. Ardıcıl blokda mənbə tezliyini 320 × nömrə fərqi / lövhədə keçən saniyə ilə hesabla. PC-yə çatmış nümunələrin saniyəlik sayını hesablamaq üçün (unikal paket sayı − 1) × 320 ifadəsini ilk və son qəbul arasındakı saniyə sayına böl.
- Bir istiqamətli ötürmə vaxtı üçün saat fərqini və qeyri-müəyyənliyi əvvəlcə ölç. Paketin son nümunə vaxtını PC vaxtına gətirib qəbul vaxtından çıx. Sinxronizasiya yoxdursa yalnız paketlərarası dəyişkənliyi bildir. Fərqli saatların xam fərqini gecikmə kimi yazma.
- Fiziki səsdən bildirişə qədər ölçmə üçün eyni zaman bazalı müşahidə ilə səsin başlanğıcını, telefon ekranını və saat reaksiyasını qeyd et. Hər marşrut üzrə nümunə sayını, median və p95-i ayrıca göstər. Simulyasiya vaxtlarını cihaz cədvəlinə yazma.
