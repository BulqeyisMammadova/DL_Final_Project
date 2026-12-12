# HomeSound demo (W5)

## Quraşdırma
1. Android Studio-da layihəni aç, telefonu USB ilə qoş (USB debugging aktiv).
2. Run (▶) ilə tətbiqi telefona yüklə.
3. İlk açılışda bildiriş icazəsinə "Allow" ver.

## Hazırkı vəziyyət
- Tətbiq mock hadisələrlə işləyir (5 düymə: other, door_knock, doorbell, alarm, baby_cry).
- Mock hadisələr MQTT ilə əvəz ediləcək (W4-dən schema/broker gözlənilir).

## Gözlənilən davranış
| Hadisə | Bildiriş | Vibrasiya |
|---|---|---|
| other | yoxdur | yoxdur |
| door_knock | "Qapı döyülür" | var |
| doorbell | "Qapı zəngi" | var |
| alarm | "Alarm səsi" | var |
| baby_cry | "Uşaq ağlaması" (ayrıca) | var |

## Sınaq nəticələri (real cihazda doldurulacaq)
| Sınaq | Nəticə | Qeyd |
|---|---|---|
| Kilidli ekran | | |
| Tətbiq fonda | | |
| Bildiriş icazəsi verilməyib | | |
| Reconnect (köhnə hadisə yenidən göstərilmir) | | |
| Təkrar event_id (ikinci bildiriş yaranmır) | | |
| Do Not Disturb açıq | | |
| HONOR Watch 4: mətn | | |
| HONOR Watch 4: vibrasiya | | |