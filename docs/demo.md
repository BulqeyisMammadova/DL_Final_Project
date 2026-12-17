# HomeSound demo (W5)

## Quraşdırma

1. Android Studio-da layihəni aç, telefonu USB ilə qoş (USB debugging aktiv).
2. Run (▶) ilə tətbiqi telefona yüklə.
3. İlk açılışda bildiriş icazəsinə "Allow" ver.
4. HONOR Health-də saatı telefona qoş, Notifications bölməsində HomeSound-u yandır.
5. HomeSound və HONOR Health üçün batareya məhdudiyyətini söndür.
6. Saatı qola tax (aşağıdakı qeydə bax).

## Hazırkı vəziyyət

* Tətbiq mock hadisələrlə işləyir (5 düymə: other, door_knock, doorbell, alarm, baby_cry).
* Bütün hadisələr tək giriş nöqtəsindən keçir: `HomeSoundEvent` data class və `handleEvent(event)` funksiyası. MQTT-dən gələn hadisə də bu funksiyaya verilir, dublikat qoruması və bildiriş məntiqi dəyişmir.
* MQTT hissəsi W4 tərəfindən tətbiqə inteqrasiya oluna bilər (W5 üçün giriş nöqtəsi hazırdır). Bu halda W4 broker, topic və JSON formatını təyin edir. Tətbiqdə MQTT kitabxanası (`hivemq-mqtt-client`) və INTERNET icazəsi əlavə edilib.

## Gözlənilən davranış

|Hadisə|Bildiriş|Vibrasiya|
|-|-|-|
|other|yoxdur|yoxdur|
|door_knock|"Qapı döyülür"|var|
|doorbell|"Qapı zəngi"|var|
|alarm|"Alarm səsi"|var|
|baby_cry|"Uşaq ağlaması" (ayrıca hadisə)|var|

## Sınaq nəticələri (real cihazda)

|Sınaq|Nəticə|Qeyd|
|-|-|-|
|Kilidli ekran|qismən|Vibrasiya gəldi, bildiriş kilid ekranında görünmədi (telefon ayarı)|
|Tətbiq fonda|keçdi|Bildiriş fonda qaldı|
|Bildiriş icazəsi verilməyib|keçdi|İcazə yoxdursa bildiriş yaranmır|
|Reconnect (köhnə hadisə yenidən göstərilmir)|sınanmadı|MQTT inteqrasiyasından sonra|
|Təkrar event_id (ikinci bildiriş yaranmır)|keçdi|Uzun basış, yalnız Toast çıxdı, bildiriş və vibrasiya olmadı|
|Do Not Disturb açıq|keçdi|DND açıq olanda bildiriş və vibrasiya əvvəlki kimi gəldi (DND istisnaları səbəbindən ola bilər, Samsung ayarı yoxlanılmayıb)|
|HONOR Watch 4: mətn|keçdi|door_knock, doorbell, alarm, baby_cry mətni saata gəldi; other və təkrar event_id üçün heç nə gəlmədi|
|HONOR Watch 4: vibrasiya|keçdi|4 hadisənin hamısı üçün vibrasiya var, ekran yanır|

## Məlum məhdudiyyətlər

* Saat qolda olmayanda mətn saata gəlir, amma vibrasiya və ekranın yanması olmur. Bu HONOR Watch 4-ün wear detection xüsusiyyətidir, tətbiqdən asılı deyil. Demo zamanı saat qolda olmalıdır.
* Hər sinif üçün fərqli vibrasiya ritmi saatda yoxlanılmayıb. Əsas tələb mətn və standart vibrasiyadır.
* Hadisələr hələ mock düymələrlə yaradılır, MQTT ilə real səs-saat axını sınaqdan keçirilməyib.