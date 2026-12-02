# Pilot deneyi: eğitimsiz temel yöntemler

Komutlar: `python scripts/evaluation/split_pilot.py`, ardından
`python scripts/evaluation/compare_baselines.py`. Ham sonuç: `baselines_pilot.json`.

Yöntem 16 çizimlik pencerenin (7,5 çizim/s) yalnız ilk ve son çizimini görür; ürettiği 14 ara
çizim, kayıttan çıkarılan çizimlerle karşılaştırılır. Hiçbir yöntem eğitilmemiştir ve hiçbiri
hareket planını kullanmaz.

## Çizgi çizimleri, ayrılmış test klipleri (c03, c06, c09, c16; 17 pencere)

| Yöntem | PSNR (yüksek iyi) | SSIM (yüksek iyi) | Hareketli bölge hatası, 0-255 (düşük iyi) | Süre, s |
| --- | --- | --- | --- | --- |
| Tutma (yakın anahtar çizim) | 20,52 | **0,875** | 32,7 | 0,001 |
| Çapraz geçiş | **21,31** | 0,857 | 32,2 | 0,014 |
| Optik akış | 21,10 | 0,871 | **30,3** | 0,065 |

## Boyalı çizimler, c10 (16 örtüşen pencere; üslup bu klipte ayarlandığı için test değildir)

| Yöntem | PSNR | SSIM | Hareketli bölge hatası | Eklem hatası, yüksekliğin %'si (düşük iyi) |
| --- | --- | --- | --- | --- |
| Tutma | 17,15 | **0,856** | 44,6 | 13,9 |
| Çapraz geçiş | **17,81** | 0,850 | 46,2 | **13,0** |
| Optik akış | 17,67 | 0,848 | **42,1** | 13,5 |

## Okuma

- Optik akış, hareketli bölgede iki veri kümesinde de en düşük hatayı verir; ancak fark küçüktür
  ve eklem hatası yöntemler arasında ayrışmaz (%13-14). İki saniyelik bir hareketi yalnız uç
  çizimlerden tahmin etmek, bu yöntemlerin hiçbiriyle çözülmemektedir.
- SSIM'e göre hiç ara çizim üretmeyen "tutma" kazanır. Kare benzerliği tek başına hareketi
  ölçmez; öneri formundaki olay sırası ölçütüne bu nedenle ihtiyaç vardır.
- Pencere sayısı küçüktür ve tek katılımcı vardır; güven aralığı verilmemiştir.

## Öneri formundaki hedeflerle karşılaştırma

| Hedef | Şu anki durum |
| --- | --- |
| M3, M3c'yi olay sırasında ≥10 puan geçer (≥100 test penceresi) | Gerçek veride ölçülmedi. Sentetik pozlarda plan %100, karıştırılmış plan %41,7 ([POSE_STAGE.md](POSE_STAGE.md)); bu sonuç insan hareketi için kanıt değildir. |
| Ters planda ters sıra ≥%60 | Sentetik pozlarda %100; gerçek veride ölçülmedi. |
| İlk ve son kare girdiyle %100 aynı | Karşılaştırılan üç yöntemde her pencerede sağlandı (kopyalama). |
| Model sürümü ve süre %100 kayıtlı | İşçi her işte kaydediyor (`test_worker.py`). |
| Medyan üretim ≤5 dk (≥24 GB GPU) | Önerilen model henüz yok. Temel yöntem dizüstünde 1 s altında. |
| ≥640 video, 8 katılımcı | 23 klip, 1 katılımcı; 20'si işlendi. |
