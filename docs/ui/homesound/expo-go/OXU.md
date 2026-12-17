# HomeSound Flow · iPhone sınağı

Bu paket iPhone-da HomeSound interfeysini və iOS-un yerli bildirişini sınamaq üçündür. Kompüterdən layihəni açmaq üçün Expo Go istifadə olunur. Əsas ekrandakı ayrıca HomeSound veb tətbiqi ilə tarixçə paylaşılmır.

## Başlat

1. iPhone-da [Expo Go](https://apps.apple.com/az/app/expo-go/id982107779) tətbiqini quraşdır. Bu paket Expo SDK 58 və iOS 16.4 və ya daha yeni versiya üçündür.
2. iPhone və Windows 10/11 kompüterini eyni etibarlı Wi-Fi şəbəkəsinə qoş.
3. [HomeSound qovluğunun](../) hamısını saxla. Bu qovluqdakı **BASLA.cmd** faylını iki dəfə kliklə. İlk açılışda internet lazımdır. Uyğun Node.js yoxdursa, skript rəsmi nodejs.org saytından Windows x64 və ya ARM64 üçün Node.js 24.24.0 arxivini endirir, SHA-256 dəyərini yoxlayır və %LOCALAPPDATA%\HomeSoundFlow\runtime qovluğuna çıxarır. Sonra layihənin paketlərini npm ilə həmin layihənin içində quraşdırır. Terminalı açıq saxla.
4. Terminaldakı QR kodu iPhone kamerası ilə oxut və **Expo Go** ilə aç. Tətbiq yerli şəbəkəyə giriş istəsə, icazə ver.

## Telefon və saat

1. **Sınaq → Qapı zəngi** seç və iOS bildiriş icazəsi istəyəndə təsdiqlə.
2. **Gördüm** düyməsinə hələ toxunma. Bildirişin 8 saniyəyə planlandığını bildirən mətn çıxanda iPhone-u kilidlə. **Gördüm** gözləyən bildirişi ləğv edir.
3. Kilid ekranında **HomeSound · Sınaq** başlıqlı bildirişi yoxla. Sistem bunu **Expo Go** adı ilə göstərə bilər. Şəklə baxmaq üçün bildirişin üzərində barmağını saxla. Bildirişə toxunanda həmin hadisə açılır.
4. Saat iPhone-a qoşulmalıdır. iPhone-da Settings → Bluetooth → HONOR Watch 4 → ⓘ → Share System Notifications seçimini və HONOR Health-də bildirişlərin ötürülməsini yoxla. Fiziki saatda görünüş və titrəyiş telefonla saatın ayarlarından asılıdır. **Saatda bax** yalnız önizləmədir.

İcazə bağlıdırsa, iPhone-da **Settings → Notifications → Expo Go** bölməsində bildirişləri və kilid ekranında göstərilməsini aktivləşdir. Fokus rejimini də yoxla.

## Qoşulma alınmasa

- Node.js avtomatik hazırlanmasa, [Node.js 24 LTS](https://nodejs.org/en/download) quraşdır və BASLA.cmd faylını yenidən aç. QR görünmürsə, CMD pəncərəsindəki ilk xətaya bax. BASLA.cmd yerləşən qovluqda PowerShell açıb `npm.cmd ci --ignore-scripts --no-audit --no-fund` və sonra `npm.cmd start` əmrlərini ayrıca işlədə bilərsən.
- QR açılır, ancaq layihə yüklənmirsə, hər iki cihazın eyni yerli şəbəkədə olduğunu və Expo Go üçün **Local Network** icazəsini yoxla. Bəzi qonaq şəbəkələri cihazlararası əlaqəni bloklayır.
- Sınağı bitirmək üçün terminalda **Ctrl+C** bas.

## Əhatə dairəsi

İnterfeys, ikonlar və animasiyalar paketdədir. Tarixçə həmin Expo layihəsinin telefon yaddaşında saxlanır. Sınaq hadisəsini düymə yaradır. Bu versiyada mikrofon, MQTT, uzaq serverdən push və saat üçün ayrıca proqram yoxdur. İcazə veriləndən sonra hər sınaq üçün bir yerli bildiriş 8 saniyə sonraya planlanır. Dörd sinfin PNG şəkli layihəyə daxildir. Şəkil əlavə edilə bilməsə, proqram mətnlə davam edir. Kilid ekranındakı şəkli, titrəyişi və saatda necə görünəcəyini əməliyyat sistemi idarə edir.
