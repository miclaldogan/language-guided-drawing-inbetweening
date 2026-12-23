# İster durum tablosu

23 Aralık 2026 itibarıyla 51 isterin 41 tanesi tamam, 10 tanesi kısmendir. "Tamam", kabul
ölçütlerinin her birinin bir test ya da kayıtlı bir denetimle görüldüğü anlamına gelir. Ölçütler:
[REQUIREMENTS.md](../REQUIREMENTS.md).

| İster | Konu | Durum | Kanıt ya da eksik |
| --- | --- | --- | --- |
| [FR-01](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/16) | Account, sign-in and sign-out | Tamam | `test_auth.py`, `test_account.py`; tarayıcı denetimi |
| [FR-02](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/17) | Work is visible only to its owner | Tamam | `test_assets.py`, `test_jobs.py`, `test_drawings.py`; stres testinde 404 |
| [FR-03](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/18) | Upload two key drawings | Tamam | `test_assets.py`; 19 sürpriz resim |
| [FR-04](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/19) | English motion instruction | Tamam | `checks/surprise.py`; oluşturma ekranı |
| [FR-05](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/20) | Instruction to a reviewed plan | Tamam | `test_plans.py`; dil ölçümü 40/41 |
| [FR-06](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/21) | In-between generation | Kısmen | İlk ve son kare eşit, model servis olarak çalışıyor. **Eğitilmiş model yok; plan sırası karelere yansımıyor** |
| [FR-07](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/22) | Asynchronous job status | Tamam | `test_jobs.py`, `test_worker.py` |
| [FR-08](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/23) | Play and download the result | Tamam | `test_jobs.py`; tarayıcı denetimi |
| [FR-09](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/24) | Personal library of generations | Tamam | `test_jobs.py`; kitaplık ekranı |
| [FR-10](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/25) | Generation record | Tamam | `test_worker.py`; sonuç ekranında "How it was made" |
| [FR-11](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/26) | Data pipeline scripts | Tamam | `tests/`, `docs/dataset/PIPELINE.md` |
| [FR-12](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/27) | Training and evaluation scripts | Kısmen | Temel yöntemler ve plan / karıştırılmış plan / plansız karşılaştırması var. **M2, M3, M3c ve R0 koşulmadı** |
| [FR-13](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/28) | E-mail verification | Tamam | `test_identity.py` |
| [FR-14](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/29) | Sign up and sign in with Google and GitHub | Kısmen | `test_oauth.py` sahte sağlayıcıyla geçiyor. Gerçek Google ve GitHub hesabıyla denenmedi |
| [FR-15](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/30) | Link and unlink sign-in methods | Kısmen | `test_oauth.py`; FR-14 ile aynı eksik |
| [FR-16](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/31) | Change e-mail address | Tamam | `test_identity.py` |
| [FR-17](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/32) | Two-factor: authenticator app | Tamam | `test_identity.py` |
| [FR-18](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/33) | Two-factor: e-mail and SMS codes | Kısmen | E-posta kodu tamam; SMS yerel kutuyla sınandı, Twilio ile gönderilmedi |
| [FR-19](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/34) | Recovery codes | Tamam | `test_identity.py` |
| [FR-20](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/35) | Sessions and devices | Tamam | `test_identity.py` |
| [FR-21](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/36) | Security history and alerts | Tamam | `test_identity.py` |
| [FR-22](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/37) | Profile | Tamam | `test_identity.py`, `test_privacy.py` |
| [FR-23](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/38) | Preferences | Tamam | `test_identity.py` |
| [FR-24](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/39) | Download my data | Tamam | `test_privacy.py` |
| [FR-25](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/40) | Delete my account | Tamam | `test_privacy.py` |
| [FR-26](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/41) | Drawing studio: pen input | Kısmen | `e2e/draw.mjs` taklit kalemle basınç, eğim ve avuç reddini doğruluyor. Gerçek tabletle denenmedi |
| [FR-27](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/42) | Drawing studio: brushes | Tamam | `e2e/draw.mjs` |
| [FR-28](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/43) | Drawing studio: layers | Tamam | `e2e/draw.mjs` |
| [FR-29](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/44) | Drawing studio: selection and transform | Tamam | `e2e/draw.mjs` |
| [FR-30](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/45) | Drawing studio: fill, shapes, text and colour | Tamam | `e2e/draw.mjs`, `engine.test.ts` |
| [FR-31](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/46) | Drawing studio: canvas and guides | Kısmen | `e2e/draw.mjs`; iki parmakla yakınlaştırma gerçek dokunmatik ekranda denenmedi |
| [FR-32](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/47) | Drawing studio: animator's tools | Tamam | `e2e/draw.mjs` |
| [FR-33](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/48) | Drawing studio: undo, autosave and versions | Tamam | `test_drawings.py`, `engine.test.ts`, `e2e/draw.mjs` |
| [FR-34](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/49) | Drawing studio: import and export | Tamam | `e2e/draw.mjs` |
| [FR-35](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/50) | Organise drawings | Tamam | `test_drawings.py` |
| [FR-36](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/51) | Retry and reuse a generation | Tamam | Sonuç ekranı, `test_jobs.py` |
| [FR-37](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/52) | Notifications | Tamam | `test_privacy.py` |
| [FR-38](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/53) | Help and legal pages | Tamam | Tarayıcı denetimi |
| [NFR-01](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/54) | Security baseline | Tamam | `test_auth.py`; [test raporu](TEST_RAPORU.md), bölüm 4 |
| [NFR-02](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/55) | Generation time | Tamam | ToonCrafter, L4 24 GB: 105–130 s; hedef en çok 300 s |
| [NFR-03](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/56) | Consistent jobs after a crash | Tamam | `deploy/crash_drill.sh`, `test_worker.py` |
| [NFR-04](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/57) | Reproducibility | Tamam | Tohum ve sürüm kayıtlı; gerçek veri eğitimi yeniden çalıştırıldığında aynı sonuç alındı |
| [NFR-05](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/58) | Privacy and consent | Kısmen | Katılımcılardan imzalı onam alındı; kayıtlar ve belgeler depoda yok, silme süreci yazılı. **Depodaki form metni hâlâ taslak** |
| [NFR-06](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/59) | Tests | Tamam | [Test raporu](TEST_RAPORU.md) |
| [NFR-07](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/60) | Installation with Docker Compose | Tamam | `deploy/up.sh` |
| [NFR-08](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/61) | Rate limits and lockout | Tamam | `test_identity.py`, `test_surprise_inputs.py` |
| [NFR-09](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/62) | Accessibility | Kısmen | `e2e/audit.mjs`: 24 sayfada axe sorunu yok. Ekran okuyucuyla elle deneme yapılmadı |
| [NFR-10](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/63) | Responsive and touch | Kısmen | `e2e/audit.mjs`: yatay kaydırma yok. Kare şeridi 32×40 px, iki alan 36 px yüksek |
| [NFR-11](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/64) | Drawing performance | Tamam | Ölçüm issue #64'te |
| [NFR-12](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/65) | Operations | Tamam | `deploy/README.md` |
| [NFR-13](https://github.com/miclaldogan/language-guided-drawing-inbetweening/issues/66) | Secrets and configuration | Tamam | `deploy/.env.example`, `docs/SETUP_CREDENTIALS.md` |
