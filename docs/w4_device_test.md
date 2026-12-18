# W4 real cihaz sınağı və demo qərarı

18 dekabr 2026 · Komandanın fiziki cihaz sınağı

Demo üçün əsas yol INMP441 → NodeMCU ESP8266 → Wi-Fi → Windows noutbuk → yerli MQTT xidməti → iPhone Safari-dir. Safari səhifəsi açıq qalır. HONOR Watch 4 üçün əlavə bildiriş ntfy vasitəsilə iPhone-a çatır və telefon onu saata ötürür. Demo üçün Android tələb olunmur.

| Yoxlama | Müşahidə |
| --- | --- |
| ESP8266 və INMP441 | Wi-Fi ilə canlı səs noutbuka çatdı. Lövhə ayrıca enerji mənbəyinə keçirildikdən sonra şəbəkəyə yenidən qoşuldu. |
| Noutbuk və iPhone | MQTT yoxlaması keçdi. Real səsə uyğun bildiriş iPhone-da göründü. |
| HONOR Watch 4 | Ayrı ntfy sınağında mətn və vibrasiya müşahidə edildi. Bəzi emojilər ulduz kimi göründü. |
| Səsin başlanmasından telefonda bildirişə qədər gecikmə | Ölçülməyib. İnterfeysdəki 1,935 saniyə analiz pəncərəsidir. Bir kadrda görünən 42 ms yalnız emal vaxtıdır. |

Bu sınaq W4 bağlantısını təsdiqləyir. V3.3 Free profili ilə real cihazda təkrar sınaq hələ sənədləşdirilməyib. Oflayn Free qiymətləndirməsində hər klipə bir qərar verilir. V3.3 tətbiqinin standart profilində qapı zəngi üçün əlavə 90% həddi və döyülmə üçün 2,5 saniyədə ən azı 3 zərbə şərti var.

Gecikməni ölçmək üçün səs mənbəyini və iPhone ekranını eyni videoda qeydə alın. Hər sınaqda səsin başlanğıcından ilk görünən bildirişə qədər vaxtı hesablayın. Ən azı 5 sınağın medianını, minimumunu, maksimumunu və çatmayan bildiriş sayını ayrıca göstərin. Saatın gecikməsini ayrıca ölçün.
