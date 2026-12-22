# Kullanıcı çalışması protokolü

**Durum: hazırlandı, uygulanmadı.** Hedef en az 10 katılımcı ve ortalama ≥3,5/5'tir.

## Uygulama (kişi başı yaklaşık 15 dakika)

1. Katılımcıya adının ve çizimlerinin raporda yer almayacağı, istediği an bırakabileceği söylenir.
   Yalnız `K01`, `K02` gibi bir kod kaydedilir.
2. Kurulum `deploy/up.sh` ile açılır; her katılımcı kendi hesabını yapmacık bir e-posta ile oluşturur.
3. Yardım edilmeden üç görev verilir. Her görev için başarı (1/0) ve süre (saniye) yazılır:
   - G1: Verilen iki resmi yükle ve "önce yürüsün, sonra eğilsin" anlamına gelen İngilizce bir cümle yaz.
   - G2: Planı denetle, iki hareketin sırasını değiştir ve animasyonu üret.
   - G3: Sonucu kare kare incele ve MP4 olarak indir.
4. Aşağıdaki ifadeler 1 (hiç katılmıyorum) ile 5 (tamamen katılıyorum) arasında puanlanır.

| Kod | İfade |
| --- | --- |
| S1 | Ne yapmam gerektiğini her adımda anladım. |
| S2 | Gösterilen plan yazdığım cümleyle uyuşuyordu. |
| S3 | Planı düzeltmek kolaydı. |
| S4 | Üretilen ara kareler iki resim arasında inandırıcı bir hareket oluşturdu. |
| S5 | Hata ve uyarı mesajları ne yapacağımı söyledi. |
| S6 | Bu aracı kısa bir animasyon denemesi için yeniden kullanırdım. |

5. Son soru açık uçludur: "En çok neyi değiştirirdiniz?"

S4 modelin, diğerleri arayüzün değerlendirmesidir; rapora ayrı ayrı yazılmalıdır. Güncel yöntem planı
izlemediği için S4'ün düşük çıkması beklenir ve olduğu gibi raporlanmalıdır.

## Hesap

Yanıtlar `kod,g1,g1_s,g2,g2_s,g3,g3_s,s1,s2,s3,s4,s5,s6` başlıklı bir CSV dosyasına yazılır:

```bash
python scripts/evaluation/user_study.py data/interim/user_study.csv
```

Betik görev başarısını, medyan süreleri, ifade ortalamalarını ve ortalama için %95 bootstrap güven
aralığını verir. On kişiden az yanıt varsa bunu çıktıda belirtir.
