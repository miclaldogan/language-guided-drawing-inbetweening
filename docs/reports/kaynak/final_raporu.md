---
title: "Cue: Anahtar Karelerden Animasyona"
subtitle: "Final Raporu · Yapay Zeka ve Veri Mühendisliği Tasarımı"
date: "23 Aralık 2026"
lang: tr
---

# Özet

Aynı başlangıç ve bitiş çizimi arasında birden fazla geçerli hareket bulunmaktadır. Bir karakter önce yürüyüp sonra eğilebilir ya da önce eğilip o hâlde yürüyebilir; iki uç çizim bu sırayı belirlemez. Bu projede, hareket sırasını İngilizce bir cümleyle tarif etmeye izin veren bir web stüdyosu geliştirilmiş ve yazılı sıranın üretilen hareketi ne ölçüde yönlendirebildiği araştırılmıştır.

Ürün tarafında hedefe ulaşılmıştır. Cue, iki resmin yüklenmesinden MP4 dosyasının indirilmesine kadar uçtan uca çalışmakta ve tek komutla HTTPS üzerinden kurulmaktadır. Cümleyi hareket planına çeviren katman, ayrılmış test cümlelerinin 40/41'ini (%97,6) doğru okumuştur. Kırk eşzamanlı kullanıcıyla yapılan stres testinde sunucu hatası oluşmamıştır.

Araştırma tarafında ana hedefe ulaşılamamıştır. Öneri formunda planlanan LoRA ve plan modülü eğitilmemiş, çekilen videoların hesaplama kaynağı sınırı nedeniyle yalnız 104 klibi deneylerde kullanılabilmiştir. Aynı soru daha küçük bir poz modeliyle gerçek çekimler üzerinde sınanmış; plan hareketin zamanlamasını etkilemiş, ancak model yeni kişilerde düz çizgi ara değerlemesini geçememiştir. Bu nedenle onaylanan plan, üründe saklanmakta fakat üretilen kareleri henüz değiştirmemektedir.

# Problem ve amaç

Geleneksel iki boyutlu animasyonda anahtar çizimler arasındaki karelerin elle hazırlanması zaman almaktadır. Güncel video modelleri bu kareleri üretebilmektedir. Ancak bu modeller, iki uç görüntü arasındaki olası hareketlerden birini kendileri seçmektedir. Hikâye çoğu zaman bu seçimde saklıdır: önce sıçrayıp sonra çömelmek bir iniş, önce çömelip sonra sıçramak bir saldırı izlenimi verir.

Projenin iki amacı vardır:

1. İki resim ve bir cümleden kısa animasyon üreten, gerçek kullanıcıya açılabilecek nitelikte bir web stüdyosu geliştirmek.
2. Hareket planının üretilen hareketi etkileyip etkilemediğini, aynı kapasiteli bir kontrol modeliyle karşılaştırarak ölçmek.

ToonCrafter \[1\], iki çizim arasında on altı kare üretebilen bir modeldir ve bu projede hazır ağırlıklarıyla kullanılmıştır. Uç karelerden üretimi inceleyen \[2\] ve ek kontroller ekleyen \[3\] çalışmalarında olay sırası ayrıca ölçülmemektedir. TempoControl \[4\] metinden videoya üretimde zamanlamayı yönlendirmektedir.

# Sistem

## Kullanım akışı

Kullanıcı iki resmi yükler ya da stüdyonun çizim ekranında çizer. Ardından hareketi en fazla üç adımda İngilizce olarak tarif eder. Sistem cümleden anladığı sırayı beş şeritli bir plan hâlinde gösterir; kullanıcı adımların yerini değiştirebilir, silebilir ya da ekleyebilir. Anlaşılmayan cümleler nedeni belirtilerek reddedilir. Plan onaylandıktan ve çizim üslubu seçildikten sonra iş kuyruğa girer.

![Cümleden çıkarılan plan. Kullanıcı sırayı onaylamadan üretim başlamaz.](sekil/plan.png){width=12.5cm}

![Sonuç ekranı. Kullanılan yöntem, tohum ve süre her iş için kaydedilir. Buradaki kareler optik akış temel yöntemiyle üretilmiştir; çift görüntü bu yöntemin bilinen sınırıdır.](sekil/sonuc.png){width=12.5cm}

## Mimari

| Bileşen | Teknoloji | Görev |
|:-----------|:---------------|:-------------------------|
| Web | React 19, Vite, Caddy | Arayüz, HTTPS, güvenlik başlıkları |
| API | FastAPI | Hesap, doğrulama, plan, iş ve sonuç uç noktaları |
| Veritabanı | PostgreSQL 18 | Üst veriler ve iş kuyruğu |
| İşçi | Python | Kuyruktan iş alma, on altı kare ve MP4 üretimi |
| GPU servisi | ToonCrafter | İsteğe bağlı; 24 GB bellekli ayrı makine |
| Bakım | Python | Kaybolan işlerin kapatılması, süresi dolan verinin silinmesi |

Üretim uzun sürdüğü için API'den ayrılmıştır; böylece modelin yavaşlaması siteyi durdurmamaktadır. İş kuyruğu için ayrı bir sistem yerine PostgreSQL kullanılmıştır. Bu karar sayesinde işin durumu ile kredi hareketi tek işlemde değişmekte, yarım kalan kayıt oluşmamaktadır. GPU servisi yanıt vermezse iş, optik akış yöntemiyle tamamlanmakta ve bu durum kayda geçmektedir.

## Dil katmanı

Cümleler kural tabanlı bir çözümleyiciyle okunmaktadır. Dil modeli yerine kuralların seçilmesinin nedeni, sonucun her seferinde aynı olması ve reddetme gerekçesinin açıkça söylenebilmesidir. Çözümleyici on bir hareketi, eş anlamlılarını, tek harflik yazım hatalarını ve "before", "after", "but first" gibi sıra değiştiren yapıları tanımaktadır.

# Veri

Dokuz katılımcıdan, kişi başına yirmiden fazla video çekilmiştir. Katılımcı sayısı öneri formundaki sekiz kişilik hedefi aşmış, video sayısı ise 640 hedefine doğru ilerlemekle birlikte bu sayıya henüz ulaşmamıştır.

Hesaplama kaynağı sınırlı olduğu için bu kayıtların tamamı eğitimde kullanılmamıştır. Deneyler, ilk üç çekimden gelen 104 klip (yaklaşık 19 dakika, beş-altı kişi) ile yürütülmüştür. Bunların son iki çekimindeki 81 klip elle etiketlenmiş, 256 olaydan 546 poz penceresi çıkarılmıştır. Gerçek veri deneyinde pencereler kişiye göre ayrılmıştır: 355 eğitim, 191 test. Test kişileri eğitimde hiç kullanılmamıştır.

Kullanılan veri plandan üç açıdan farklıdır. Eğitime giren klip sayısı hedefin altındadır. Klipler çoğunlukla diz üstü kadrajda ve elde çekilmiş, bu nedenle ayak bilekleri görünmemiştir. Etiketler tek kişi tarafından verildiği için etiketleyiciler arası uyum hesaplanamamıştır.

Kayıtlar kişisel veridir ve katılımcılardan imzalı onam alınmıştır. Kayıtlar ve onam belgeleri bu nedenle paylaşılmamaktadır. Depoda, bu raporda ve tanıtım videosunda hiçbir katılımcı görüntüsü bulunmamaktadır.

# Deneyler ve sonuçlar

## Hedeflerle karşılaştırma

| Öneri formundaki hedef | Sonuç | Durum |
|:----------------------|:---------------------------|:------------|
| 8 katılımcı, 640 video | 9 katılımcı, kişi başına 20'den fazla video; deneylerde 104 klip | Kısmen |
| Planlı model kontrolü ≥10 puan geçer | Planlanan modeller eğitilmedi; küçük poz modelinde üstünlük yok | Ölçülmedi |
| Ters planda ters sıra ≥%60 | Yalnız sentetik veride %100 | Kanıtlanmadı |
| Uç kareler girdiyle %100 aynı | Her işte sağlanıyor, testle denetleniyor | Sağlandı |
| Model sürümü ve süre %100 kayıtlı | Şemada zorunlu | Sağlandı |
| Medyan üretim ≤5 dakika | L4 GPU'da 105–130 saniye | Sağlandı |
| Plan çıkarım doğruluğu ≥%80 | %97,6 (40/41) | Sağlandı |
| ≥10 kişilik kullanıcı çalışması | Protokol hazır, uygulanmadı | Ölçülmedi |

## Dil katmanı

Ölçüm için 120 cümle, kurallar gösterilmeden, yalnız hareket listesi verilerek bir dil modeline yazdırılmıştır. Cümleler rastgele iki yarıya bölünmüş, kurallar yalnız geliştirme yarısına bakılarak düzeltilmiştir. Test yarısında doğru okunan cümle oranı 29/41'den (%70,7) 40/41'e (%97,6) çıkmıştır. Anlaşılmaması gereken 16 cümlenin tamamı reddedilmiştir. Cümleler tek bir yazarın üslubunu taşıdığından, gerçek kullanıcılarda oranın daha düşük olması beklenebilir.

## Plan hareketi yönlendiriyor mu?

İki uç pozdan ve plandan ara pozları üreten küçük bir model eğitilmiştir. Planın etkisini ayırmak için aynı model, planları karıştırılmış veriyle de eğitilmiştir. Sentetik kukla verisinde planlı model her zaman doğru sırayı üretmiş, karıştırılmış planlı model ise yaklaşık yarısında doğru sıraya ulaşmıştır. Bu sonuç yöntemin çalıştığını göstermekte, insan hareketi için kanıt oluşturmamaktadır.

| Gerçek çekimler, yeni kişiler | Eklem hatası (gövde boyu) | Zamanlama hatası | Plan 6 kare kayınca |
|:-------------------------|:------------:|:-----------:|:-----------:|
| Düz çizgi, eğitimsiz | **0,271** | 0,167 | 0,0 kare |
| Yalnız uç pozlar | 0,334 | 0,175 | 0,2 kare |
| Karıştırılmış plan (kontrol) | 0,333 | 0,171 | 0,0 kare |
| Plan | 0,335 | 0,166 | **2,0 kare** |
| Plan, 100STYLE ön eğitimi | 0,325 | **0,164** | **2,0 kare** |

Plan kaydırıldığında hareket de aynı yönde kaymıştır; kontrol modelinde bu etki görülmemiştir. Dolayısıyla model planı dikkate almaktadır. Buna karşın öğrenilen modellerin tümü eklem konumunda düz çizginin gerisinde kalmıştır. En olası neden, eğitimde yalnız iki kişinin bulunması ve modelin yeni bir kişiye genellenememesidir. Etiketlerin sınırı da göz önünde tutulmalıdır: kaydın kendisi bile zamanlama ölçütünde 0,159 almaktadır ve bu değer modeller arasındaki farktan büyüktür.

## Hazır video modelleri

ToonCrafter, birinci aşamanın ürettiği pozlarla yönlendirildiğinde eğitimde bulunan kişilerde belirgin biçimde iyileşmiş (Chamfer uzaklığı 8,12'den 3,84'e), yeni kişilerde ise çapraz geçişi geçememiştir (10,38'e karşı 8,81). İlk sonuç sızıntı içerdiği için başarı olarak yorumlanmamalıdır. Yine de darboğazın yerini göstermektedir: çizim modeli verilen pozu izleyebilmekte, sorun yeni kişinin pozunu tahmin etmektedir.

On dört milyar parametreli Wan 2.1 \[6\] modeli aynı iki kareyle, cümleli ve cümlesiz çalıştırılmıştır. Karşılaştırılabilen altı pencerenin dördünde cümle hatayı azaltmıştır. Bu kadar küçük bir örnekte dörde iki sonuç, şanstan ayırt edilemez.

# Test ve güvenlik

| Test | Sonuç |
|:------------------------------|:----------------------------------|
| Otomatik testler | 142 araştırma, 163 backend, 110 veritabanı, 10 çizim motoru testi geçti |
| Stres | 40 eşzamanlı kullanıcı, saniyede 357 okuma, p95 184 ms, 0 sunucu hatası |
| Çökme tatbikatı | Kaybolan iş kapatıldı ve kredisi iade edildi; veritabanı dönünce sistem 4 saniyede düzeldi |
| Sürpriz girdi | 19 bozuk ya da alışılmadık resim ve 17 cümle: 36/36 |
| Erişilebilirlik | 24 sayfada otomatik WCAG 2.2 A/AA denetimi: 0 sorun |

Testler, geliştirme sırasında görülmeyen hataları ortaya çıkarmıştır. Bunların en önemlisi, vekil sunucu arkasında bütün ziyaretçilerin tek bir kayıt sınırını paylaşmasıdır; birkaç kayıttan sonra yeni kullanıcı kabul edilmeyecekti. Bir diğeri, beş katmanlı bir çizimin dışa aktarılmasının 13 saniye sürmesidir. Her iki hata da düzeltilmiştir. Ayrıntılar test raporundadır. Bağımsız bir sızma testi yapılmamıştır.

# Öneri formundan sapmalar

- **Yöntem.** ToonCrafter üzerine LoRA \[5\] ve plan modülü eğitmek yerine, planı önce poza, pozu sonra çizime dönüştüren iki aşamalı bir yol denenmiştir. Bu yol, planın etkisini az veri ve küçük bir modelle ölçmeye olanak vermiştir.
- **Hareketler.** Yüz ve bakış hareketleri kapsam dışında bırakılmış, bütün beden hareketleri seçilmiştir. Kullanılan çözünürlükte yüz yaklaşık 30 piksel kalmaktadır.
- **Veri.** Katılımcı hedefi aşılmış, ancak hesaplama kaynağı sınırı nedeniyle eğitimde kayıtların yalnız bir bölümü kullanılmıştır. Çekim düzeni de plandan farklıdır.
- **Ürün.** Çizim stüdyosu, üslup dönüştürme ve kredi sistemi başlangıç kapsamına eklenmiştir.

Bu kapsam değişikliklerinin ders sorumlusunca onaylanması gerekmektedir.

# Sınırlar ve gelecek çalışma

Elde edilen en önemli bulgu, planın bir modele öğretilebildiği, ancak az sayıda kişiden öğrenilen hareketin başka kişilere taşınamadığıdır. Bu nedenle sonraki adım daha büyük bir model değil, eğitime daha fazla kişinin katılmasıdır. Önerilen sıra şöyledir:

1. Dokuz katılımcının henüz kullanılmayan kayıtlarının etiketlenip eğitime katılması; eksik kalan sahnelerin sabit kamerayla, bütün beden görünecek biçimde çekilmesi.
2. İkinci bir etiketleyiciyle uyumun ölçülmesi.
3. Poz modelinin yeni kişilerde düz çizgiyi geçip geçmediğine bakılması; ancak geçerse çizim aşamasına bağlanması.
4. Hazır protokolle en az on kişilik kullanıcı çalışmasının yapılması.

Ürünün ticari kullanımından önce onam kapsamlarının, model ağırlıklarının ve kodun lisansının ayrıca incelenmesi gerekmektedir.

# Kaynaklar

\[1\] Xing, J., Liu, H., Xia, M., Zhang, Y., Wang, X., Shan, Y., & Wong, T.-T. (2024). ToonCrafter: Generative cartoon interpolation. ACM Transactions on Graphics, 43(6). https://doi.org/10.1145/3687761

\[2\] Wang, X., Zhou, B., Curless, B., Kemelmacher-Shlizerman, I., Holynski, A., & Seitz, S. M. (2025). Generative inbetweening: Adapting image-to-video models for keyframe interpolation. International Conference on Learning Representations (ICLR). arXiv:2408.15239

\[3\] Tanveer, M., Zhou, Y., Niklaus, S., Mahdavi-Amiri, A., Zhang, H., Singh, K. K., & Zhao, N. (2025). MultiCOIN: Multi-modal COntrollable video INbetweening [Ön baskı]. arXiv:2510.08561

\[4\] Schiber, S., Lindenbaum, O., & Schwartz, I. (2026). TempoControl: Temporal attention guidance for text-to-video models. IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR). arXiv:2510.02226

\[5\] Hu, E. J., Shen, Y., Wallis, P., Allen-Zhu, Z., Li, Y., Wang, S., Wang, L., & Chen, W. (2022). LoRA: Low-rank adaptation of large language models. International Conference on Learning Representations (ICLR). arXiv:2106.09685

\[6\] Wan-AI. Wan2.1-FLF2V-14B-720P-Diffusers [Model ağırlıkları]. Hugging Face. https://huggingface.co/Wan-AI/Wan2.1-FLF2V-14B-720P-Diffusers

# Ek: Teslim edilenler

| Teslim | Depodaki yeri |
|:---------------------------|:--------------------------------------|
| Kaynak kod ve kurulum | `app/`, `src/`, `deploy/up.sh` |
| Nihai değerlendirme | `docs/experiments/FINAL_EVALUATION.md` |
| Test raporu | `docs/reports/TEST_RAPORU.md` |
| İster durum tablosu (51 ister) | `docs/reports/ISTER_DURUM_TABLOSU.md` |
| Model kartı, veri kartı | `docs/MODEL_CARD.md`, `docs/dataset/DATASET_CARD.md` |
| Kullanıcı kılavuzu, sunum | `docs/reports/` |

Depo: <https://github.com/miclaldogan/language-guided-drawing-inbetweening>
