# HomeSound demo (W5)

## V3.4.3 bildiriş yolları

1. [Quraşdırma qaydasına](deployment.md) uyğun olaraq `hardware\BASLA.cmd` ilə aç. Aktiv nümayiş varsa ikinci nüsxəni başlatma. Yerli animasiyanı sınamaq üçün iPhone-da cari sessiyanın Flow səhifəsini Safari-də açıq saxla. **MQTT-ni yoxla** bağlantını və brauzer cavabını sınayır. Bu addım mikrofondan səs almır.
2. **Wi-Fi ilə başlat** seçiləndə lövhədən gələn PCM axınını kompüterdəki Chrome worker emal edir. `other` səssizdir. Sinif üzrə təkrar bildirişə beş saniyə fasilə verilir. Yeni Flow sessiyası cari hadisə nömrəsindən başlayır.
3. iPhone-da Bark tətbiqinə bildiriş icazəsi ver. PC-də **Bark bildirişləri** bölməsinə cihaz açarını və ya tətbiqdəki tam `https://api.day.app/` keçidini daxil et. Razılıq xanasını işarələ və **Bark-ı aktiv et** seç. Hər sessiyada ayrıca razılıq lazımdır. Açarı və keçidi paylaşma.
4. Bark üçün Safari-ni bağlaya bilərsən. Saatı Bluetooth ilə qoş, bildiriş yönləndirməsini yoxla və telefonu kilidlə. Mikrofon qarşısında real səs yarat. WAV önizləməsi və MQTT bağlantı sınağı Bark-a göndərilmir. **Bark qəbul etdi** yalnız server cavabıdır. iPhone bildirişini, saatdakı mətni və vibrasiyanı ayrıca qeyd et.
5. Expo Go ön planda HTTP sorğusu edir və icazə olduqda yerli bildiriş yarada bilir.

## Cihaz sınağı üçün boş protokol

Hər sınaq üçün faktiki səsi, modeli, tək bir hadisənin başlanğıcını, telefon və saatda göründüyü vaxtı qeyd et. Eyni saatla ölçülmüş gecikmələri millisaniyə ilə yaz. Ölçülməyən xana boş qalır.

| Marşrut və ssenari | İcazə | Ön plan / fon | Kilidli ekran | Telefon bildirişi | Saat mətni | Vibrasiya | Telefon ms | Saat ms | Qeyd |
|---|---|---|---|---|---|---|---|---|---|
| Safari · MQTT bağlantı sınağı | | | | | | | | | |
| Safari · fiziki səs → model | | | | | | | | | |
| Bark → iPhone · fon | | | | | | | | | |
| Bark → iPhone → HONOR Watch 4 · kilidli | | | | | | | | | |
| Bark · icazə rədd edilib | | | | | | | | | |
| Android · mock düyməsi | | | | | | | | | |
| Android · real MQTT | | | | | | | | | |
| Wi-Fi kəsilib bərpa olunub | | | | | | | | | |
| Digər səs, danışıq, masa döyülməsi | | | | | | | | | |

## Android quraşdırması

1. Android Studio-da layihəni aç, telefonu USB ilə qoş (USB debugging aktiv).
2. Run (▶) ilə tətbiqi telefona yüklə.
3. İlk açılışda bildiriş icazəsinə "Allow" ver.
4. HONOR Health-də saatı telefona qoş, Notifications bölməsində HomeSound-u yandır.
5. HomeSound və HONOR Health üçün batareya məhdudiyyətini söndür.
6. Saatı qola tax (aşağıdakı qeydə bax).

## Hazırkı vəziyyət

* Mock sınağında beş düymə ilə tətbiqin bildiriş məntiqi yoxlanılır.
* Android-də real MQTT sınağı üçün ayrıca əlçatan LAN brokeri, `homesound/events` mövzusuna hadisələri ötürən körpü və tətbiqdə uyğun abunəçi tələb olunur. V3.4.3 daxili brokeri yalnız kompüterdəki iki müştəri üçündür. Bu branch-dəki Android düymələri mock hadisə yaradır.

## Gözlənilən davranış

|Hadisə|Bildiriş|Vibrasiya|
|-|-|-|
|other|yoxdur|yoxdur|
|door_knock|"Qapı döyülür"|var|
|doorbell|"Qapı zəngi"|var|
|alarm|"Alarm səsi"|var|
|baby_cry|"Uşaq ağlaması" (ayrıca hadisə)|var|

## Əvvəlki Android mock sınaqları (real cihazda)

|Sınaq|Nəticə|Qeyd|
|-|-|-|
|Kilidli ekran|qismən|Vibrasiya gəldi, bildiriş kilid ekranında görünmədi (telefon ayarı)|
|Tətbiq fonda|keçdi|Bildiriş fonda qaldı|
|Bildiriş icazəsi verilməyib|keçdi|İcazə yoxdursa bildiriş yaranmır|
|Reconnect (köhnə hadisə yenidən göstərilmir)|sınanmadı|MQTT inteqrasiyasından sonra|
|Təkrar event_id (ikinci bildiriş yaranmır)|keçdi|Uzun basış, yalnız Toast çıxdı, bildiriş və vibrasiya olmadı|
|Do Not Disturb açıq|keçdi|DND açıq olanda bildiriş və vibrasiya əvvəlki kimi gəldi (DND istisnaları səbəbindən ola bilər, Samsung ayarı yoxlanılmayıb)|
|HONOR Watch 4 · mətn|keçdi|door_knock, doorbell, alarm, baby_cry mətni saata gəldi. other və təkrar event_id üçün heç nə gəlmədi|
|HONOR Watch 4 · vibrasiya|keçdi|4 hadisənin hamısı üçün vibrasiya var, ekran yanır|

## Məlum məhdudiyyətlər

* Saat qolda olmayanda mətn saata gəlir, amma vibrasiya və ekranın yanması olmur. Bu HONOR Watch 4-ün wear detection xüsusiyyətidir, tətbiqdən asılı deyil. Demo zamanı saat qolda olmalıdır.
* Hər sinif üçün fərqli vibrasiya ritmi saatda yoxlanılmayıb. Əsas tələb mətn və standart vibrasiyadır.
* Cədvəldəki əvvəlki nəticələr mock hadisələrə aiddir. Real səsdən saata qədər çatdırılma ayrıca sınaq gözləyir.
