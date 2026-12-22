# Nihai değerlendirme

Bu belge öneri formundaki nicel hedefleri ölçülen sonuçlarla karşılaştırır. Ölçülmeyen hiçbir hedef
"sağlandı" olarak gösterilmemiştir. Ham özetler: [`real_data_results.json`](real_data_results.json),
[`language_results.json`](language_results.json), [`baselines_pilot.json`](baselines_pilot.json),
[`../reports/stress.json`](../reports/stress.json).

## 1. Hedefler ve sonuçlar

| Öneri formundaki hedef | Sonuç | Durum |
| --- | --- | --- |
| 8 katılımcı, 640 video | 9 katılımcı, kişi başına 20'den fazla video; 640 henüz tamamlanmadı. Kaynak sınırı nedeniyle deneylerde 104 klip kullanıldı (yaklaşık 19 dakika, beş-altı kişi); 81'i elle etiketlendi, 546 poz penceresi çıkarıldı | Kısmen |
| M3, aynı kapasiteli kontrolü (M3c) olay sırasında ≥10 puan geçer (≥100 test penceresi) | M2, M3 ve M3c (ToonCrafter üzerine LoRA ve plan modülü) eğitilmedi. Aynı soru daha küçük bir poz modeliyle soruldu: planı alan model, karıştırılmış planla eğitilen kontrolünü gerçek veride geçemedi | Ölçülmedi |
| Ters planda ters sıraya uyum ≥%60 | Yalnız sentetik pozlarda %100. Gerçek çekimlerde ölçülmedi | Kanıtlanmadı |
| İlk ve son kare girdiyle %100 aynı | Her işte girdi kareleri doğrudan yerleştirilir; `test_worker.py` piksel eşitliğini denetler | Sağlandı |
| Üretimde model sürümü ve süre %100 kayıtlı | Şema ve işçi her iş için zorunlu tutar | Sağlandı |
| Bir klip için medyan süre ≤5 dk (≥24 GB GPU) | ToonCrafter, NVIDIA L4 (24 GB): çalıştırma başına yaklaşık 105–130 s. Temel yöntem CPU'da medyan 0,23 s | Sağlandı |
| Plan çıkarım doğruluğu ≥%80 | Ayrılmış yarıda 40/41 (%97,6); önceki kurallarla 29/41 (%70,7) | Sağlandı (bkz. 5) |
| Olay etiketinde iki etiketleyici, Cohen κ ≥0,7 | Etiketleri tek kişi verdi | Ölçülmedi |
| ≥10 kişilik kullanıcı çalışması, ≥3,5/5 | Yapılmadı. Protokol ve hesap betiği hazır: [USER_STUDY_TR.md](USER_STUDY_TR.md) | Ölçülmedi |

Öneri formu, araştırma hedefinin tutmaması hâlinde sonucun negatif bulgu olarak raporlanmasını ve
ürünün plansız çalışmasını öngörmüştü. Varılan durum budur: ürün uçtan uca çalışmaktadır, ancak
**onaylanan plan üretilen kareleri henüz etkilemez.** Arayüz bunu kullanıcıya açıkça söyler.

## 2. Temel yöntemler (gerçek çizgi çizimleri, 17 test penceresi)

| Yöntem | PSNR ↑ | SSIM ↑ | Hareketli bölge hatası ↓ |
| --- | --- | --- | --- |
| Tutma | 20,52 | **0,875** | 32,7 |
| Çapraz geçiş | **21,31** | 0,857 | 32,2 |
| Optik akış (üründeki yedek yöntem) | 21,10 | 0,871 | **30,3** |

Hiç ara kare üretmeyen "tutma" SSIM'de en iyi görünmektedir. Kare benzerliği bu nedenle hareketin
doğruluğu için tek başına yeterli değildir. Ayrıntı: [PILOT_BASELINES.md](PILOT_BASELINES.md).

## 3. Planın poza etkisi (birinci aşama)

Birinci aşama, iki uç pozdan ve plandan 14 ara pozu üretir. Sentetik kukla verisinde plan ile sıra
doğruluğu %100, karıştırılmış planla yaklaşık %48'dir ([POSE_STAGE.md](POSE_STAGE.md)). Bu sonuç kodun
ve düzeneğin çalıştığını gösterir; insan hareketi için kanıt değildir.

Aynı model gerçek çekimlerde, kişiye göre ayrılmış bölmede denendi (355 eğitim, 191 test penceresi;
test kişileri eğitimde yok; üç tohum, ortalama ± standart sapma):

| Koşul | Eklem hatası (gövde boyu) ↓ | Zamanlama hatası ↓ | Plan 6 kare kaydırılınca hareketin kayması |
| --- | --- | --- | --- |
| Doğrusal (eğitimsiz) | **0,271** | 0,167 | 0,0 |
| Yalnız uç pozlar | 0,334 ± 0,006 | 0,175 ± 0,001 | 0,2 |
| Karıştırılmış plan (kontrol) | 0,333 ± 0,005 | 0,171 ± 0,003 | 0,0 |
| Plan | 0,335 ± 0,005 | 0,166 ± 0,001 | **2,0** |
| Plan, 100STYLE ön eğitimi | 0,325 ± 0,001 | **0,164** ± 0,003 | **2,0** |
| Kaydın kendisi (üst sınır) | – | 0,159 | – |

- Öğrenilen modellerin hiçbiri eklem konumunda düz çizgiyi geçememiştir. Eğitimde yalnız iki kişi
  bulunması en olası nedendir; model yeni bir kişinin hareketine genellenememektedir.
- Plan zamanlamayı ölçülebilir biçimde etkilemektedir: plan kaydırıldığında hareket aynı yönde kayar,
  kontrol modelinde kaymaz. Etki, planın tam izlenmesi hâlinde beklenen 6 karenin üçte biri kadardır
  ve yalnız dokuz olayda ölçülebilmiştir.
- Zamanlama hatasındaki fark küçüktür; düz çizgi ile plan arasında anlamlı bir üstünlük
  gösterilememiştir.

## 4. Hazır video modelleri (ikinci aşama)

**ToonCrafter, poz çizgisiyle yönlendirme** (Chamfer uzaklığı, 240×320'de piksel; düşük iyi):

| Yöntem | Birinci aşamanın görmediği 3 kişi | Eğitimde bulunan 2 kişi |
| --- | --- | --- |
| Çapraz geçiş | **8,81** | 8,47 |
| ToonCrafter, doğrusal yönlendirme | 9,20 | 8,41 |
| ToonCrafter, birinci aşama yönlendirmesi (güçlü) | 9,94 | 4,16 |
| ToonCrafter, yönlendirmesiz | 9,97 | 8,12 |
| ToonCrafter, birinci aşama yönlendirmesi | 10,38 | **3,84** |
| Çizimi poza göre bükme | 10,54 | 4,66 |

Sağ sütundaki iyi sonuç sızıntıdır: birinci aşama bu kişilerin hareketini eğitimde görmüştür.
Yine de iki aşamalı fikrin sınırını gösterir. Doğru poz verildiğinde ToonCrafter hareketi izler;
darboğaz çizim modeli değil, yeni kişide poz tahminidir. Beş pencere istatistiksel sonuç için azdır.

**Wan 2.1 FLF2V (14 milyar parametre), cümleyle ve cümlesiz** (yeni iki kişi, on pencere). Beden pozu
bütün karelerde yalnız altı pencerenin her iki sürümünde de bulunabilmiştir:

| Koşul (6 pencere) | Eklem hatası ↓ | Zamanlama hatası ↓ |
| --- | --- | --- |
| Düz çizgi | **0,448** | **0,160** |
| Wan, yalnız iki kare | 0,541 | 0,174 |
| Wan, iki kare ve cümle | 0,521 | 0,164 |

Cümle altı pencerenin dördünde hatayı azaltmıştır. Örnek bu kadar küçükken dörde iki, yazı tura
sonucundan ayırt edilemez. Ayrıca cümle verildiğinde poz bulunamayan pencere sayısı birden dörde
çıkmaktadır. Hazır bir modele cümle vermenin olay sırasını denetlediği gösterilememiştir.

## 5. Dil katmanı

120 cümle, proje kuralları gösterilmeden, yalnız hareket listesi verilerek bir dil modeline
yazdırıldı ve geliştirme ile test yarılarına bölündü. Kurallar yalnız geliştirme yarısına ve
senaryo kataloğuna bakılarak düzeltildi.

| Ölçüm | Önceki kurallar | Yeni kurallar |
| --- | --- | --- |
| Test: sıra tam doğru, desteklenen planlar | 29/41 (%70,7) | **40/41 (%97,6)** |
| Test: sıra tam doğru, bütün geçerli cümleler | 34/46 | 45/46 |
| Test: anlaşılmaması gerekeni reddetme | 16/16 | 16/16 |
| Geliştirme: sıra tam doğru, desteklenen planlar | 25/38 | 38/38 |
| Senaryo kataloğu (geliştirmede kullanıldı) | 21/60 | 59/60 |

Sınırlar: Bütün cümleler aynı modelin üslubunu taşır ve küme küçüktür; gerçek kullanıcı cümlelerinde
doğruluk daha düşük olabilir. Kullanıcı planı görüp düzelttiği için yanlış okuma sessiz kalmaz.
Tekrar: `python scripts/evaluation/evaluate_language.py --final`.

## 6. Sonucun geçerlilik sınırları

- Klipler telefonla, elde ve WhatsApp sıkıştırmasıyla çekilmiştir; çoğu diz üstü kadrajdadır.
- Aynı klipten gelen pencereler bağımsız değildir. Pencere sayısı kişi sayısı yerine geçmez.
- Test bölmesinde iki kişi vardır; kişiler arası güven aralığı verilmemiştir.
- Zamanlama ölçütünde kaydın kendisi 0,159 almaktadır. Etiket ile sinyal arasındaki bu uyumsuzluk,
  modeller arasındaki farktan büyüktür.

## 7. Tekrarlama

```bash
python scripts/evaluation/evaluate_language.py --final     # dil katmanı, veri gerekmez
python scripts/training/train_pose_stage.py --synthetic --final --seed 0
python scripts/experiments/train_plan_v2.py 3              # yerel çekimler gerekir
python scripts/evaluation/collect_results.py               # yerel sonuçları özetler
```

Çekimler kişisel veri olduğu için depoda yoktur; gerçek veri deneyleri yalnız proje sahibinin
bilgisayarında tekrarlanabilir. GPU deneylerinin paketleme ve puanlama betikleri
`scripts/experiments/` altındadır.
