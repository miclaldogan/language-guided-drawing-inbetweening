---
title: "Cue Kullanıcı Kılavuzu"
subtitle: "Sürüm 1.0"
date: "23 Aralık 2026"
lang: tr
---

# Cue ne yapar

Cue, iki resim arasındaki kareleri çizer. Siz ilk ve son kareyi verirsiniz, arada ne olduğunu İngilizce bir cümleyle anlatırsınız; Cue on altı karelik kısa bir animasyon üretir.

**Bilmeniz gereken bir sınır:** Cue cümlenizdeki sırayı okur, gösterir ve kaydeder. Ancak bugünkü yöntem kareleri çizerken bu sırayı henüz izlemez. Pozlar birbirinden çok uzaksa arada çift görüntü oluşabilir.

# Kurulum

Docker ve Compose eklentisi kurulu bir bilgisayarda depo klasöründe şu komut çalıştırılır:

```
deploy/up.sh
```

İlk çalıştırma birkaç dakika sürer. Bittiğinde tarayıcıda **https://localhost:8443** adresi açılır. Sertifika yerel olduğu için tarayıcı bir kez uyarır; "Gelişmiş" bölümünden devam edilebilir. Sunucuya kurulum `deploy/README.md` dosyasında anlatılır.

# Hesap açma

1. **Start free** düğmesine basın; ad, e-posta ve parola girin, koşulları kabul edin.
2. Yeni hesaba 20 kredi yüklenir. Bir animasyon 10 kredidir.
3. E-postanıza gelen bağlantıyla adresinizi doğrulayın. Yerel kurulumda e-posta sunucusu yoksa ileti sunucudaki giden kutusuna yazılır.

![Hesap açma ekranı](sekil/kayit.png){width=11cm}

# İlk animasyon

## 1. Resimleri ekleyin

**New animation** sayfasında ilk ve son resmi ekleyin. Dosya sürükleyebilir, **browse** ile seçebilir, **Draw it here** ile çizebilir ya da **My drawings** içinden alabilirsiniz.

- PNG, JPEG, WebP, AVIF, GIF, BMP ve TIFF kabul edilir; en çok 25 MB.
- İki resimde aynı karakter, aynı boyda ve sade bir arka planda olmalıdır.
- Birbirine yakın pozlar daha iyi sonuç verir.

![İki resim eklendiğinde devam düğmesi açılır](sekil/resimler.png){width=12.5cm}

## 2. Hareketi anlatın

Cümle İngilizce yazılır ve en çok üç hareket içerir. İsterseniz boş bırakıp yalnız resimlerle ilerleyebilirsiniz.

| Bölge | Tanınan hareketler | Örnek |
|:----------|:---------------------------|:-------------------------|
| Yer değiştirme | yürüme, öne sıçrama, geri adım, basamağa çıkma | *Walk forward, then bow.* |
| Yükseklik | çömelme | *Hop forward, then crouch.* |
| Gövde | eğilme | *Before bowing, she walks forward.* |
| Baş | yukarı bakma, başı eğme | *Look up, then step back.* |
| Kollar | iki kolu kaldırma, öne uzatma, ileriyi gösterme | *Raise both arms, then hop forward.* |

**Preview plan** düğmesi cümleden anlaşılan sırayı gösterir. Adımları oklarla taşıyabilir, silebilir ya da listeden ekleyebilirsiniz. Sıra doğruysa **This is the order I mean** kutusunu işaretleyin.

![Hareket planı](sekil/plan.png){width=12.5cm}

## 3. Üslubu seçin ve üretin

Altı seçenekten birini seçip **Generate** düğmesine basın. Sayfayı kapatabilirsiniz; iş bitince bildirim gelir. İş başarısız olursa ya da iptal ederseniz krediniz geri yüklenir.

![Üslup seçimi](sekil/uslup.png){width=12.5cm}

## 4. Sonucu inceleyin

Video olarak oynatabilir ya da **Frame by frame** ile kare kare ilerleyebilirsiniz. **Download MP4** videoyu, **Frames (ZIP)** kareleri indirir. **Duplicate and edit** aynı resimlerle yeni bir deneme açar.

![Sonuç ekranı](sekil/sonuc.png){width=12.5cm}

# Çizim stüdyosu

Fırça, silgi, dolgu, seçim, şekil ve metin araçları soldadır. Fırça ayarları, renk, katmanlar ve kılavuz çizgileri sağ paneldedir. Son resmi çizerken **Onion skin** ilk resmi soluk olarak altta gösterir, **Flip** iki resim arasında geçiş yapar.

![Çizim stüdyosu](sekil/cizim.png){width=12.5cm}

| Tuş | İşlev | Tuş | İşlev |
|:------|:--------------------|:---------|:---------------------|
| B | Fırça | Ctrl+Z | Geri al |
| E | Silgi | Ctrl+Shift+Z | Yinele |
| G | Dolgu | \[ ve \] | Fırçayı küçült, büyült |
| I | Renk al | X | İki rengi değiştir |
| M, L | Dikdörtgen, kement seçim | O | Alttaki resmi göster |
| V | Taşı ve dönüştür | 0 | Sayfayı sığdır |

Çizim cihazda kendiliğinden saklanır; **Save** sunucuya yeni bir sürüm kaydeder. Windows'ta kalem basıncı için tablet sürücüsünde "Windows Ink" açık olmalıdır.

# Hesap ve gizlilik

- **Sign-in methods** ve **Two-step verification**: parola, kimlik doğrulama uygulaması, kurtarma kodları.
- **Devices**: açık oturumlar; tanımadığınız oturumu kapatabilirsiniz.
- **Privacy and data**: bütün verinizi ZIP olarak indirin ya da hesabı silin. Silme yedi gün içinde geri alınabilir; sonra dosyalar ve kayıtlar kalıcı olarak silinir.
- Çizimlerinizi yalnız siz görürsünüz; model eğitiminde kullanılmazlar.
- Ödemeler test kipindedir, karttan para çekilmez.

# Sorun giderme

| Ne görüyorsunuz | Ne yapmalı |
|:---------------------------|:--------------------------------------|
| "No known motion was found in this instruction." | Cümleyi İngilizce yazın ve yukarıdaki hareketlerden birini kullanın |
| "instructions with a negation are not read" | Ne olmayacağını değil, ne olacağını yazın |
| "Only one … motion is allowed per plan." | Aynı bölgeden iki hareket seçilmiş; birini çıkarın |
| Resim okunamadı | HEIC, PDF, PSD ve SVG dosyalarını PNG ya da JPEG olarak kaydedin |
| Çok fazla deneme uyarısı | Belirtilen süre kadar bekleyin |
| Karelerde çift görüntü | Birbirine daha yakın iki poz deneyin |
| Sayfa açılmıyor | `docker compose --env-file deploy/.env ps` ile hizmetleri denetleyin |

Sistemi durdurmak için `docker compose --env-file deploy/.env down` kullanılır; veriler korunur.
