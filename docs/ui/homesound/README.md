# HomeSound mobil interfeysi

Bu interaktiv prototip evdəki səslərin telefonda və saatda necə göstərilə biləcəyini nümayiş etdirir. İstifadəçi hadisənin səbəbini həm mətndən, həm də şəkildən tanıya bilir.

![HomeSound əsas ekranı, qapı zəngi bildirişi və nümunə saat ekranı](preview.jpg)

## Prototipi açmaq

Bu qovluqdakı [index.html](index.html) faylını kompüterə endirib Chrome və ya Edge-də açın. Şrift, ikonlar və animasiya faylın içindədir. İnternet və əlavə quraşdırma lazım deyil.

1. Əsas ekrandan **Qapı zəngi** seçin.
2. **Saatda bax** düyməsi ilə bildirişin saatdakı nümunəsini açın. Böyük ekranda saat telefonun yanında da görünür.
3. Telefona qayıdıb **Gördüm** düyməsini basın. Hadisə **Tarixçə** bölməsində qalır.
4. **Körpə ağlayır** seçib başlığın, şəklin və titrəyiş nümunəsinin dəyişdiyini yoxlayın.
5. **Sınaq** bölməsində **Fon səsi** seçin. Yeni hadisə bildirişi açılmamalıdır.

## Səs sinifləri

| Modelin etiketi | Ekrandakı mətn | Şəkil |
| --- | --- | --- |
| `other` | Fon səsi | Bildiriş açılmır |
| `door_knock` | Qapı döyülür | Qapı |
| `doorbell` | Qapı zəngi | Zəng |
| `alarm` | Siqnal səsi | Siqnal işığı |
| `baby_cry` | Körpə ağlayır | Əmzik |

## Sınağın əhatəsi

Düymələr nümunə hadisələr yaradır. Prototip mikrofonu açmır, modeli işə salmır və fiziki saata bildiriş göndərmir. Nümunə tarixçə səhifə yenilənəndə sıfırlanır. Saatdakı şəkil və titrəyiş dizayn təklifidir. Android tətbiqinin cihaz sınağı üçün [demo təlimatına](../../demo.md) baxın.

Şrift Inter, 400 və 700 çəkilərindədir. SIL Open Font License mətni HTML faylına daxildir.
