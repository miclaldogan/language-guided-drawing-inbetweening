# Yapay Zeka ve Veri Mühendisliği Tasarımı - Proje Takvimi

Proje, konu belirleme haftası (Hafta 0) ve ardından 10 haftalık geliştirme sürecinden oluşur.
Durum sütunu 23 Aralık 2026 itibarıyladır.

| Hafta | Konu | Teslim / İster | Kontrol | Durum |
| --- | --- | --- | --- | --- |
| 0 | Konu + Öneri Formu | Öneri formu (en fazla 5 sayfa), GitHub reposu açık, hocalar collaborator olarak ekli | Repoya teslim | Form hazır, repo açık; collaborator listesi elle doğrulanmalı |
| 1 | Diyagramlar | Use case diyagramı, sistem mimarisi, en az 3 akış diyagramı (hata dallarıyla), AI pipeline diyagramı, isterlerin GitHub Issues'a aktarılması | Repoya teslim | Diyagramlar hazır; 51 ister (38 FR, 13 NFR) Issues'ta (#16-#66), bkz. `docs/REQUIREMENTS.md` |
| 2 | Mockup + Veritabanı | Figma tıklanabilir prototip (en az 6 ekran), ER diyagramı, şema, veri sözlüğü, teknoloji yığını tablosu | Repoya teslim - Sınıfta 5 dk sunum | Veritabanı hazır; mockup 6 ekran HTML olarak tıklanabilir, **Figma dosyası yok** |
| 3 | Veri + AI Baseline (Demo) | Veri hazır, EDA notebook, değerlendirme için ayrılmış test seti, ilk AI prototipi (baseline), ilk metriklerin öneri formundaki nicel hedefle karşılaştırılması | Sınıfta 5 dk sunum | EDA, pilot test seti, temel yöntem ve metrikler hazır; veri pilot düzeyinde (104 klip, 5-6 kişi; hedef 640 klip, 8 kişi) |
| 4 | Backend İskeleti | Veritabanı ve migration'lar, kimlik doğrulama, temel endpoint'ler, Swagger/Postman dokümantasyonu, .env.example | Repoya teslim | Hazır |
| 5 | Frontend + Ara Demo (Demo) | Mockup'a uygun arayüz, frontend-backend-veritabanı bağlı CRUD akışı, 2-3 AI deneyi ve karşılaştırma tablosu | Canlı demo | Hazır; gerçek çekimlerle plan deneyi ve iki hazır video modeliyle karşılaştırma `docs/experiments/FINAL_EVALUATION.md` içinde |
| 6 | AI Entegrasyonu | Model servis olarak bağlı, girdi doğrulama ve hata yönetimi, sonuçlar veritabanında, hata analizi | Repoya teslim | Hazır; ToonCrafter GPU servisi ve yedek temel yöntem bağlı. **Planı izleyen eğitilmiş model yok** |
| 7 | MVP (Demo) | Uçtan uca çalışan sistem, sürpriz girdi testi, ister durum tablosu | Canlı demo | Hazır; sürpriz girdi 36/36, ister durum tablosu `docs/reports/ISTER_DURUM_TABLOSU.md` |
| 8 | Deploy | Canlı link / APK / exe veya Docker, model canlı ortamda çalışıyor, loglama | Repoya teslim | Hazır; `deploy/up.sh` ile Docker Compose, HTTPS, loglama |
| 9 | Stres Testi + Güvenlik | Stres testi senaryosu ve çıktıları, birim/entegrasyon testleri, AI uç durum testleri, güvenlik kontrolü | Repoya teslim | Hazır; `docs/reports/TEST_RAPORU.md`. Kullanıcı çalışması yapılmadı, protokolü hazır |
| 10 | Final | Final rapor, kullanıcı kılavuzu, demo videosu, repoda v1.0 tag'i, 10-15 dk sunum ve canlı demo | Final sunumu | Final rapor, kullanıcı kılavuzu, sunum ve demo videosu hazır; v1.0 etiketi ve final sunumu bekliyor |

## Notlar

- Demo haftaları 2, 3, 5, 7 ve 10'dur; bu haftalarda sınıfta canlı gösterim yapılır.
- Diğer haftalarda teslimler GitHub reposuna yapılır; dokümanlar `docs/` klasöründe bulunur.
- Sürekli commit atılmalıdır; iki kişilik gruplarda iki üyenin de commit'i görünmelidir.

## Teslimlerin yeri

| Hafta | Yer |
| --- | --- |
| 1 | `docs/architecture/` (diyagramlar, mimari, AI pipeline), `docs/BACKLOG.md` |
| 2 | `docs/architecture/database-and-diagrams-v2/`, `app/frontend/public/studio/` (mockup), `docs/reports/` |
| 3 | `notebooks/01-data-exploration/pilot_eda.ipynb`, `docs/dataset/PILOT_SPLIT.json`, `docs/experiments/PILOT_BASELINES.md` |
| 4 | `app/backend/`, `docs/api/openapi.json` (Swagger: `/api/docs`), `app/backend/.env.example` |
| 5 | `app/frontend/src/studio/`, `app/backend/dev/run_local.sh`, `docs/experiments/` |
| 6 | `app/backend/cue_api/worker.py`, `app/gpu/`, `docs/experiments/FINAL_EVALUATION.md` |
| 7 | `docs/reports/ISTER_DURUM_TABLOSU.md`, `docs/reports/TEST_RAPORU.md` (bölüm 6) |
| 8 | `compose.yaml`, `deploy/` |
| 9 | `docs/reports/TEST_RAPORU.md`, `app/backend/checks/`, `app/frontend/e2e/` |
| 10 | `docs/reports/` (rapor, kılavuz, sunum), `docs/MODEL_CARD.md`, `docs/dataset/DATASET_CARD.md` |
