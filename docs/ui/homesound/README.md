# HomeSound Flow

[Canlı web demosu](https://homesound-flow-13-w3.huseyinfes14120.chatgpt.site/) · [Expo Go ilə iPhone sınağı](expo-go/OXU.md) · [W5-in əvvəlki cihaz sınaqları](../../demo.md)

HomeSound qapı döyülməsini, qapı zəngini, siqnalı və körpə ağlamasını vizual bildirişlə göstərir. Android, iPhone və web üçün dizayn, beş bölməli menyu, animasiyalar və hadisə ekranı [index.html](index.html) faylında saxlanır. [Android tətbiqi](../../../app/) cihaz bildirişlərini Kotlin ilə, iPhone isə Expo Go ilə idarə edir.

| Harada sınayırsan? | Necə açılır? | Nə baş verir? |
| --- | --- | --- |
| Web / Safari | [Canlı demo](https://homesound-flow-13-w3.huseyinfes14120.chatgpt.site/) | Bildiriş və saatın önizləməsi səhifədə görünür. |
| iPhone / Expo Go | Windows-da `expo-go\BASLA.cmd` | İcazə veriləndə sınaq hadisəsi üçün 8 saniyə sonra yerli iOS bildirişi planlanır. |
| Android | Android Studio-da repodakı `app/` qovluğunu aç | **Sınaq** bölməsində səsi seç. Telefon bildirişinə toxunanda həmin hadisə açılır. |

## İnterfeysi yoxlamaq

1. **Sınaq → Qapı zəngi** seç. Android-də bildiriş icazəsini aktiv et. Android bildirişi dərhal yaradır. Expo Go-da bildirişə icazə ver, geri sayım başlayanda iPhone-u kilidlə. **Gördüm** gözləyən bildirişi ləğv edir.
2. **Saatda bax** ilə saatın nümunə ekranını aç. Fiziki saatda bildirişin görünməsi telefonun icazələrindən və qoşulmadan asılıdır.
3. **Gördüm** düyməsinə bas. **Tarixçə** bölməsində qeydi yoxla. Hər platforma son 50 bildirişi öz yaddaşında saxlayır. “Nümunə” yazılan qeydlər demonu göstərmək üçündür.
4. **Sınaq → Fon səsi** seç. Bildiriş açılmamalıdır.

| Model etiketi | Səs | Şəkil |
| --- | --- | --- |
| `other` | Fon səsi | Bildiriş açılmır |
| `door_knock` | Qapı döyülməsi | Qapı |
| `doorbell` | Qapı zəngi | Zəng |
| `alarm` | Siqnal | Siqnal işığı |
| `baby_cry` | Körpə ağlaması | Əmzik |

Düymələr sınaq hadisələri yaradır. Saat şəkli yalnız önizləmədir. Telefon və saatdakı sistem bildirişlərinin görünüşünü həmin cihazlar idarə edir. [Köhnə cihaz sınaqlarının](../../demo.md) nəticələrini yeni APK üçün ayrıca yoxlayın.

## Android build və hadisələr

Repozitoriya daxilində `app/` və `docs/` eyni səviyyədə qalmalıdır. Android Studio ilə `app/` qovluğunu aç və Run seç. Windows terminalında repozitoriyanın kökündən debug yığımı üçün aşağıdakı əmrləri işlət.

```powershell
Set-Location .\app
.\gradlew.bat :app:assembleDebug
```

APK faylı `app/app/build/outputs/apk/debug/` qovluğunda yaranır. Gradle ortaq HTML-i cihazın daxilindəki `assets/flow/index.html` ünvanına yerləşdirir. İnterfeys açılmaq üçün internet bağlantısı tələb etmir.

- [HomeSoundEvent.fromJson](../../../app/app/src/main/java/com/homesound/app/HomeSoundEvent.kt) hadisə məlumatını oxuyur. Gözlənilən sinif xəritəsi `5class-v1`-dir.
- [MainActivity](../../../app/app/src/main/java/com/homesound/app/MainActivity.kt) daxilində `receiveEvent(event)` və `setMqttConnected(connected)` çağırışları saxlanılıb. MQTT müştərisini bu funksiyalara ayrıca qoşmaq lazımdır. Bu paket mikrofondan səs götürmür və özü brokerə bağlanmır.
- [FlowStore](../../../app/app/src/main/java/com/homesound/app/FlowStore.kt) son 200 hadisə ID-sini yoxlayır. Eyni ID ikinci bildiriş yaratmır. Fasilə veriləndə, səs söndürüləndə və ya `other` gələndə bildiriş yaranmır.
- [FlowNotifications](../../../app/app/src/main/java/com/homesound/app/FlowNotifications.kt) Android bildirişlərini yaradır. İcazə bağlıdırsa, tətbiqdəki xəbərdarlığa toxunub sistem ayarlarına keç.


## İnterfeysi yeniləmək

**Ortaq görünüşü yalnız [index.html](index.html) faylında dəyiş.** Dizayn qaydaları [DESIGN.md](DESIGN.md) faylındadır. Şriftin SIL Open Font License mətni HTML-ə daxildir.

- **Web** üçün repo kökündə aşağıdakı əmri işə sal və [lokal səhifəni](http://127.0.0.1:8080/) aç. Oflayn keş üçün `sw.js` daxilində `CACHE` versiyasını da dəyiş.
- **Expo Go** üçün terminalı bağlayıb `BASLA.cmd` faylını yenidən aç. Metro başladıqda [prepare-ui.cjs](expo-go/prepare-ui.cjs) ortaq səhifədən `expo-go/ui.js` yaradır. Həmin faylı Git-ə əlavə etmə. Yerli bildirişlər [bridge.js](expo-go/bridge.js) vasitəsilə işləyir.
- **Android** üçün ortaq HTML-i dəyişəndən sonra tətbiqi yenidən yığ. APK-da eyni səhifənin həmin yığımı saxlanır.

```powershell
python -m http.server 8080 --bind 127.0.0.1 --directory docs/ui/homesound
```

Sayta yerləşdirmək üçün yalnız `index.html`, `sw.js`, `manifest.webmanifest` və bu qovluğun kökündəki PNG fayllarını yayımla. PWA HTTPS və ya localhost tələb edir. Web QR kodu canlı demonu açır. Expo Go üçün kompüterdə terminalın verdiyi QR kodu istifadə et.
