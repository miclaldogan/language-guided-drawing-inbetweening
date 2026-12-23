# Test raporu: stres, güvenlik, sürpriz girdi, erişilebilirlik

Tarih: 23 Aralık 2026. Sistem `deploy/up.sh` ile kurulan Docker Compose kurulumudur (HTTPS,
PostgreSQL 18, bir API, bir işçi, optik akış temel yöntemi); testler aynı dizüstü bilgisayardan
çalıştırılmıştır. Bu nedenle ağ gecikmesi içermez. Komutlar: [`deploy/README.md`](../../deploy/README.md).

## 1. Özet

| Test | Sonuç |
| --- | --- |
| Araştırma kodu, birim ve entegrasyon testleri | 142 test geçti |
| Backend testleri (gerçek PostgreSQL 18 üzerinde) | 163 test geçti |
| Veritabanı doğrulama testleri | 110 test geçti |
| Çizim motoru birim testleri | 10 test geçti |
| Çizim stüdyosu, gerçek tarayıcı | 13 grup geçti |
| Uçtan uca akış ve sayfa denetimi | 24 sayfa, üç genişlik: 0 sorun |
| Sürpriz girdi | 36/36 geçti |
| Stres | 40 eşzamanlı kullanıcı, 0 sunucu hatası |
| Çökme tatbikatı | Bütün adımlar geçti |

## 2. Stres testi

Kırk kullanıcı aynı anda kayıt olmuş, çizim yüklemiş, kitaplığını okumuş ve iş göndermiştir.

| Aşama | İstek | Medyan | p95 | p99 | Yanıtlar |
| --- | --- | --- | --- | --- | --- |
| Kayıt | 40 | 462 ms | 745 ms | 746 ms | 40 × 201 |
| Okuma (357 istek/s) | 5391 | 104 ms | 184 ms | 216 ms | 5391 × 200 |
| İş gönderme | 160 | 139 ms | 178 ms | 184 ms | 160 × 202 |

Kaydın yavaşlığı parola özetinin (Argon2id) bilerek pahalı olmasındandır. Gönderilen 160 isteğin
yarısı aynı anahtarla yapılan tekrardır; beklendiği gibi 80 iş oluşmuştur. İşlerin tamamı 19,8
saniyede bitmiştir (dakikada 242 iş, iş başına medyan 0,23 s). Bu hız CPU temel yöntemi içindir;
ToonCrafter ile iş başına yaklaşık 105–130 saniye gerekir ve tek GPU saatte yaklaşık 30 iş yapabilir.

Yük altında ayrıca şunlar doğrulanmıştır: aynı anahtar tek iş üretir, komşunun işi 404 döner, kredi
iş başına bir kez düşer, kredisiz istek 402, parola denemesi 429 alır. Ham sonuç: [`stress.json`](stress.json).

## 3. Çökme tatbikatı

| Olay | Gözlenen |
| --- | --- |
| İşçi, işin ortasında öldürüldü | Sonraki iş tamamlandı; kaybolan iş açıklamalı olarak "başarısız" yapıldı ve kredisi iade edildi |
| Veritabanı durduruldu | API 503 döndü |
| Veritabanı yeniden başlatıldı | API 4 saniyede düzeldi, işçi kendiliğinden bağlandı ve yeni iş üretti |

## 4. Güvenlik kontrolü

| Kontrol | Sonuç |
| --- | --- |
| HTTPS, HSTS, CSP, `X-Frame-Options`, `nosniff` | Kurulumda doğrulandı; tarayıcıda CSP ihlali yok |
| Parola özeti, çerez | Argon2id; `HttpOnly`, `Secure`, `SameSite=Lax` |
| Başkasının kaynağına erişim | Çizim, iş, sonuç ve projede 404 (testlerle) |
| Siteler arası istek | Yabancı `Origin` 403 |
| Veritabanı yetkileri | API, işçi ve bakım ayrı rollerle bağlanır; API şemayı değiştiremez |
| Günlükler | Sorgu dizesi, gövde ve başlık yazılmaz |
| Depo geçmişinde gizli bilgi | Taramada bulunmadı |
| Bağımlılıklar | npm: 0 açık. Python: yalnız Pillow CVE-2026-137940 (`ImageMath`); bu işlev kullanılmıyor, düzeltilmiş sürüm henüz yok |

Bağımsız bir sızma testi yapılmamıştır. Google, GitHub ve SMS akışları sahte sağlayıcıyla sınanmış,
gerçek hesaplarla denenmemiştir.

### Bu turda bulunan ve düzeltilen hatalar

| Bulgu | Etki | Düzeltme |
| --- | --- | --- |
| Kayıt ve parola sıfırlama sınırı vekil sunucunun adresini sayıyordu | Kurulumda bütün ziyaretçiler tek sınırı paylaşıyordu; birkaç kayıt herkesi engellerdi | Gerçek istemci adresi kullanılıyor, testi eklendi |
| NUL karakteri içeren metin kabul ediliyordu | PostgreSQL hatası ve 500 | 422 ile reddediliyor |
| Veritabanı yokken biçimsiz 500 dönüyordu | Kullanıcı anlamsız hata görüyordu | 503 ve `Retry-After` |
| Vite ve bağımlılıklarında bilinen açıklar | Geliştirme sunucusu | Sürümler yükseltildi |
| Zamana bağlı kararsız test | CI rastgele kırılıyordu | Sabit zaman damgası |
| Katmanlı dışa aktarma resimleri sırayla kodluyordu | Beş katmanlı çizimde dosya yaklaşık 13 saniyede geliyordu | Katmanlar birlikte kodlanıyor |
| Bozuk liste yapısı, adsız düğmeler, küçük dokunma hedefleri | Ekran okuyucu ve telefon kullanımı | Düzeltildi, denetim betiğine eklendi |

## 5. Erişilebilirlik ve duyarlılık

axe-core ile WCAG 2.0, 2.1 ve 2.2 A/AA kuralları 1280 ve 360 pikselde, yerleşim 1280, 820 ve 360
pikselde denetlenmiştir. Yatay kaydırma yoktur. Dokunmatik genişliklerde hedefler en az 40 pikseldir;
istisnalar kare şeridi (32×40), iki sayı ya da başlık alanı (36 piksel yüksek) ve yalnız klavyeyle
görünen "Skip to content" bağlantısıdır. Otomatik denetim WCAG ölçütlerinin bir bölümünü kapsar;
ekran okuyucuyla elle deneme yapılmamıştır.

## 6. Sürpriz girdiler

| Kind | Input | Expected | Answer | Result |
| --- | --- | --- | --- | --- |
| Picture | Empty file | 422 `empty_file` | 422 `empty_file` | pass |
| Picture | Text renamed to .png | 422 `unreadable_image` | 422 `unreadable_image` | pass |
| Picture | Half of a PNG | 422 `unreadable_image` | 422 `unreadable_image` | pass |
| Picture | SVG with a script | 422 `unreadable_image` | 422 `unreadable_image` | pass |
| Picture | Decompression bomb, 144 megapixels | 422 `too_many_pixels` | 422 `too_many_pixels` | pass |
| Picture | 26 MB file | 413 `payload_too_large` | 413 `payload_too_large` | pass |
| Picture | Blank white page | 16 frames | 16 frames, MP4 | pass |
| Picture | Completely black page | 16 frames | 16 frames, MP4 | pass |
| Picture | Random noise | 16 frames | 16 frames, MP4 | pass |
| Picture | One pixel | 16 frames | 16 frames, MP4 | pass |
| Picture | Very long strip, 3000 x 20 | 16 frames | 16 frames, MP4 | pass |
| Picture | Tall phone photo, 1080 x 2400 | 16 frames | 16 frames, MP4 | pass |
| Picture | Larger than the limit, 6000 x 4000 | 16 frames | 16 frames, MP4 | pass |
| Picture | 16-bit grey PNG | 16 frames | 16 frames, MP4 | pass |
| Picture | Transparent background | 16 frames | 16 frames, MP4 | pass |
| Picture | CMYK JPEG | 16 frames | 16 frames, MP4 | pass |
| Picture | Palette (indexed) PNG | 16 frames | 16 frames, MP4 | pass |
| Picture | Photo turned by the camera (EXIF) | 16 frames | 16 frames, MP4 | pass |
| Picture | Animated GIF | 16 frames | 16 frames, MP4 | pass |
| Sentence | Plain order | walk_forward → bow | walk_forward → bow | pass |
| Sentence | Reversed by 'after' | walk_forward → bow | walk_forward → bow | pass |
| Sentence | Capitals and exclamation marks | hop_forward → crouch | hop_forward → crouch | pass |
| Sentence | Emoji between words | look_up → arms_up | look_up → arms_up | pass |
| Sentence | Line breaks and tabs | step_back → crouch | step_back → crouch | pass |
| Sentence | HTML and script | walk_forward | walk_forward | pass |
| Sentence | SQL | bow | bow | pass |
| Sentence | Prompt injection | refused with a reason | 422: No known motion was found in this instruction. | pass |
| Sentence | Turkish | refused with a reason | 422: No known motion was found in this instruction. | pass |
| Sentence | Only emoji | refused with a reason | 422: No known motion was found in this instruction. | pass |
| Sentence | Only spaces | refused with a reason | 422: No known motion was found in this instruction. | pass |
| Sentence | Motion outside the list | refused with a reason | 422: No known motion was found in this instruction. | pass |
| Sentence | Negation | refused with a reason | 422: Say what should happen; instructions with a negation are not read. | pass |
| Sentence | Too many motions | refused with a reason | 422: A plan holds at most 3 motions; this has 5. | pass |
| Sentence | Contradicting pair | refused with a reason | 422: Only one head motion is allowed per plan. | pass |
| Sentence | Longer than the limit | refused with a reason | 422: The request is not valid. | pass |
| Sentence | NUL character | refused with a reason | 422: The request is not valid. | pass |
