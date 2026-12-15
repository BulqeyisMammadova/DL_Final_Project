# HomeSound demo (W5)

## Quraşdırma

1. Android Studio-da layihəni aç, telefonu USB ilə qoş (USB debugging aktiv).
2. Run (▶) ilə tətbiqi telefona yüklə.
3. İlk açılışda bildiriş icazəsinə "Allow" ver.

## Hazırkı vəziyyət

* Tətbiq mock hadisələrlə işləyir (5 düymə: other, door\_knock, doorbell, alarm, baby\_cry).
* Mock hadisələr MQTT ilə əvəz ediləcək (W4-dən schema/broker gözlənilir).

## Gözlənilən davranış

|Hadisə|Bildiriş|Vibrasiya|
|-|-|-|
|other|yoxdur|yoxdur|
|door\_knock|"Qapı döyülür"|var|
|doorbell|"Qapı zəngi"|var|
|alarm|"Alarm səsi"|var|
|baby\_cry|"Uşaq ağlaması" (ayrıca)|var|

## Sınaq nəticələri (real cihazda doldurulacaq)

|Sınaq|Nəticə|Qeyd|
|-|-|-|
|Kilidli ekran|	qismən	|Vibrasiya gəldi, bildiriş kilid ekranında görünmədi (telefon ayarı)|
|Tətbiq fonda|	keçdi|Bildiriş fonda qaldı|
|Bildiriş icazəsi verilməyib|	keçdi|İcazə yoxdursa bildiriş yaranmır|
|Reconnect (köhnə hadisə yenidən göstərilmir)|	||
|Təkrar event\_id (ikinci bildiriş yaranmır)|	keçdi|Uzun basış, yalnız Toast çıxdı, bildiriş və vibrasiya olmadı|
|Do Not Disturb açıq|	keçdi|DND açıq olanda bildiriş və vibrasiya əvvəlki kimi gəldi (DND istisnaları səbəbindən ola bilər, Samsung ayarı yoxlanılmayıb)|
|HONOR Watch 4: mətn|||
|HONOR Watch 4: vibrasiya|||



