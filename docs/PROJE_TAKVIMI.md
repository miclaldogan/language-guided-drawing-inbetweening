# Yapay Zeka ve Veri Mühendisliği Tasarımı - Proje Takvimi

Proje, konu belirleme haftası (Hafta 0) ve ardından 10 haftalık geliştirme sürecinden oluşur.
Durum sütunu 3 Aralık 2026 itibarıyladır.

| Hafta | Konu | Teslim / İster | Kontrol | Durum |
| --- | --- | --- | --- | --- |
| 0 | Konu + Öneri Formu | Öneri formu (en fazla 5 sayfa), GitHub reposu açık, hocalar collaborator olarak ekli | Repoya teslim | Form hazır, repo açık; collaborator listesi elle doğrulanmalı |
| 1 | Diyagramlar | Use case diyagramı, sistem mimarisi, en az 3 akış diyagramı (hata dallarıyla), AI pipeline diyagramı, isterlerin GitHub Issues'a aktarılması | Repoya teslim | Diyagramlar hazır; 51 ister (38 FR, 13 NFR) Issues'ta (#16-#66), bkz. `docs/REQUIREMENTS.md` |
| 2 | Mockup + Veritabanı | Figma tıklanabilir prototip (en az 6 ekran), ER diyagramı, şema, veri sözlüğü, teknoloji yığını tablosu | Repoya teslim - Sınıfta 5 dk sunum | Veritabanı hazır; mockup 6 ekran HTML olarak tıklanabilir, **Figma dosyası yok** |
| 3 | Veri + AI Baseline (Demo) | Veri hazır, EDA notebook, değerlendirme için ayrılmış test seti, ilk AI prototipi (baseline), ilk metriklerin öneri formundaki nicel hedefle karşılaştırılması | Sınıfta 5 dk sunum | EDA, pilot test seti, temel yöntem ve metrikler hazır; **veri pilot düzeyinde** (23 klip, 1 kişi) |
| 4 | Backend İskeleti | Veritabanı ve migration'lar, kimlik doğrulama, temel endpoint'ler, Swagger/Postman dokümantasyonu, .env.example | Repoya teslim | Hazır |
| 5 | Frontend + Ara Demo (Demo) | Mockup'a uygun arayüz, frontend-backend-veritabanı bağlı CRUD akışı, 2-3 AI deneyi ve karşılaştırma tablosu | Canlı demo | Hazır; gerçek veriyle eğitilmiş model deneyi yok |
| 6 | AI Entegrasyonu | Model servis olarak bağlı, girdi doğrulama ve hata yönetimi, sonuçlar veritabanında, hata analizi | Repoya teslim | Temel yöntem işçi olarak bağlı; hesap güvenliği (2FA, oturumlar, OAuth) ve bakım işi hazır; **eğitilmiş model yok** |
| 7 | MVP (Demo) | Uçtan uca çalışan sistem, sürpriz girdi testi, ister durum tablosu | Canlı demo | Çizim stüdyosu ve uçtan uca akış çalışıyor; üretim temel yöntemle, sürpriz girdi testi bekliyor |
| 8 | Deploy | Canlı link / APK / exe veya Docker, model canlı ortamda çalışıyor, loglama | Repoya teslim | Bekliyor |
| 9 | Stres Testi + Güvenlik | Stres testi senaryosu ve çıktıları, birim/entegrasyon testleri, AI uç durum testleri, güvenlik kontrolü | Repoya teslim | Birim/entegrasyon testleri var; kalanı bekliyor |
| 10 | Final | Final rapor, kullanıcı kılavuzu, demo videosu, repoda v1.0 tag'i, 10-15 dk sunum ve canlı demo | Final sunumu | Bekliyor |

## Notlar

- Demo haftaları 2, 3, 5, 7 ve 10'dur; bu haftalarda sınıfta canlı gösterim yapılır.
- Diğer haftalarda teslimler GitHub reposuna yapılır; dokümanlar `docs/` klasöründe bulunur.
- Sürekli commit atılmalıdır; iki kişilik gruplarda iki üyenin de commit'i görünmelidir.

## Teslimlerin yeri (Hafta 0-5)

| Hafta | Yer |
| --- | --- |
| 1 | `docs/architecture/` (diyagramlar, mimari, AI pipeline), `docs/BACKLOG.md` |
| 2 | `docs/architecture/database-and-diagrams-v2/`, `app/frontend/public/studio/` (mockup), `docs/reports/` |
| 3 | `notebooks/01-data-exploration/pilot_eda.ipynb`, `docs/dataset/PILOT_SPLIT.json`, `docs/experiments/PILOT_BASELINES.md` |
| 4 | `app/backend/`, `docs/api/openapi.json` (Swagger: `/api/docs`), `app/backend/.env.example` |
| 5 | `app/frontend/src/studio/`, `app/backend/dev/run_local.sh`, `docs/experiments/` |
