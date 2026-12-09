# Veri Sözlüğü (PostgreSQL 18)

**Durum:** ÖNERİ, ONAYLANMADI. **OTOMATİK ÜRETİLDİ** (`tools/generate_db_artifacts.py`), tek kaynak `database/migrations/*.up.sql`. Elle düzenlemeyin.
Zaman damgaları `timestamptz` (UTC). Anahtar: **PK** birincil, **FK** yabancı, **UQ** tek sütunlu benzersiz. "Değişmez" sütunlar uygulama rollerine UPDATE yetkisi verilmeyerek korunur (bkz. Yetkiler).

## `app_user`

Hesap sahibi; sahiplik kökü (FR-01, FR-02).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK | Kullanıcı kimliği (UUID). |
| `email` | `text` | hayır |  | UQ | Küçük harfe normalize e-posta; benzersiz. |
| `password_hash` | `text` | evet |  |  | Argon2id PHC dizgesi; düz parola saklanmaz. |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  | Hesap oluşturma zamanı (UTC). |
| `display_name` | `text` | evet |  |  | Arayüzde gösterilen ad (isteğe bağlı). |
| `email_verified_at` | `timestamp with time zone` | evet |  |  |  |
| `username` | `text` | evet |  | UQ |  |
| `bio` | `text` | evet |  |  |  |
| `avatar_key` | `text` | evet |  |  |  |
| `phone` | `text` | evet |  |  |  |
| `preferences` | `jsonb` | hayır | `'{}'::jsonb` |  |  |
| `deletion_requested_at` | `timestamp with time zone` | evet |  |  |  |
| `terms_accepted_at` | `timestamp with time zone` | evet |  |  | Koşulların ve gizlilik bildiriminin kabul edildiği an (FR-14). |

**Kısıtlar:**

- `app_user_bio_len` (CHECK): `CHECK ((char_length(bio) <= 280))`
- `app_user_display_name_len` (CHECK): `CHECK (((display_name IS NULL) OR ((char_length(display_name) >= 1) AND (char_length(display_name) <= 80))))`
- `app_user_email_normalized` (CHECK): `CHECK (((email = lower(email)) AND ((char_length(email) >= 3) AND (char_length(email) <= 254))))`
- `app_user_password_hash_argon2id` (CHECK): `CHECK ((password_hash ~ '^\$argon2id\$'::text))`
- `app_user_phone_fmt` (CHECK): `CHECK ((phone ~ '^\+[1-9][0-9]{7,14}$'::text))`
- `app_user_prefs_object` (CHECK): `CHECK ((jsonb_typeof(preferences) = 'object'::text))`
- `app_user_username_fmt` (CHECK): `CHECK ((username ~ '^[a-z0-9_]{3,30}$'::text))`
- `app_user_pkey` (PK): `PRIMARY KEY (id)`
- `app_user_email_key` (UNIQUE): `UNIQUE (email)`
- `app_user_username_key` (UNIQUE): `UNIQUE (username)`

## `auth_session`

Sunucu tarafı oturum; çıkışta satır silinir (FR-01, NFR-01).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK | Oturum satırı kimliği. |
| `user_id` | `uuid` | hayır |  | FK | Oturum sahibi; kullanıcı silinince oturum da silinir. |
| `token_hash` | `bytea` | hayır |  | UQ | Ham belirtecin SHA-256 özeti (32 bayt); ham belirteç saklanmaz. |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  | Oturum açılış zamanı (UTC). |
| `last_seen_at` | `timestamp with time zone` | hayır | `now()` |  | Son görülme (en çok dakikada bir güncellenir). |
| `expires_at` | `timestamp with time zone` | hayır |  |  | Mutlak bitiş zamanı (UTC). |
| `user_agent` | `text` | evet |  |  |  |
| `ip` | `text` | evet |  |  |  |
| `authenticated_at` | `timestamp with time zone` | hayır | `now()` |  |  |

**Kısıtlar:**

- `auth_session_expiry` (CHECK): `CHECK ((expires_at > created_at))`
- `auth_session_token_hash_len` (CHECK): `CHECK ((octet_length(token_hash) = 32))`
- `auth_session_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `auth_session_pkey` (PK): `PRIMARY KEY (id)`
- `auth_session_token_hash_key` (UNIQUE): `UNIQUE (token_hash)`

## `model_version`

Üretimde kullanılan kayıtlı model yapılandırması (FR-10). Operatör yayın adımıyla eklenir.

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK | Model sürümü kimliği. |
| `name` | `text` | hayır |  |  | Model adı, örn. cue-m3, cue-m2. |
| `version_label` | `text` | hayır |  |  | Sürüm etiketi. |
| `weights_sha256` | `text` | hayır |  |  | Ağırlık dosyasının SHA-256 özeti (tekrarlanabilirlik, NFR-04). |
| `code_commit` | `text` | evet |  |  | Eğitim/çıkarım kodunun commit kimliği. |
| `training_run_ref` | `text` | evet |  |  | Deney kaydına opak başvuru; yabancı anahtar değildir. |
| `supports_plan` | `boolean` | hayır |  |  | Sürüm hareket planını kullanıyor mu (M3) yoksa yok sayıyor mu (M2). |
| `inference_defaults` | `jsonb` | hayır | `'{}'::jsonb` |  | Varsayılan çıkarım parametreleri (JSON nesnesi). |
| `is_active` | `boolean` | hayır | `false` |  | İşçinin yükleyeceği sürüm; en çok bir satır true olabilir. |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  | Kayıt zamanı (UTC). |

**Kısıtlar:**

- `model_version_defaults_object` (CHECK): `CHECK ((jsonb_typeof(inference_defaults) = 'object'::text))`
- `model_version_weights_sha256_fmt` (CHECK): `CHECK ((weights_sha256 ~ '^[0-9a-f]{64}$'::text))`
- `model_version_pkey` (PK): `PRIMARY KEY (id)`
- `model_version_name_label_key` (UNIQUE): `UNIQUE (name, version_label)`

## `media_asset`

Medya deposundaki bir dosyanın meta verisi; dosya veritabanında değildir (FR-03, FR-08).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK | Varlık kimliği. |
| `owner_id` | `uuid` | hayır |  | FK | Varlığın sahibi. |
| `kind` | `text` | hayır |  |  | Rol: start_drawing, end_drawing, result_video, frames_archive, thumbnail. |
| `storage_key` | `text` | hayır |  | UQ | Medya deposundaki göreli, opak anahtar; yetkilendirme aracı değildir. |
| `content_type` | `text` | hayır |  |  | MIME türü (image/png, image/jpeg, video/mp4, application/zip); görüntü türleri R1 kararına bağlı. |
| `byte_size` | `bigint` | hayır |  |  | Dosya boyutu (bayt). |
| `width` | `integer` | evet |  |  | Görüntü genişliği (piksel); video için de doldurulabilir. |
| `height` | `integer` | evet |  |  | Görüntü yüksekliği (piksel). |
| `sha256` | `text` | hayır |  |  | İçerik SHA-256 özeti (bütünlük denetimi). |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  | Kayıt zamanı (UTC). |
| `title` | `text` | evet |  |  | Kullanıcının çizime verdiği ad (isteğe bağlı). |
| `favourite` | `boolean` | hayır | `false` |  |  |
| `collection` | `text` | evet |  |  |  |
| `trashed_at` | `timestamp with time zone` | evet |  |  |  |

**Kısıtlar:**

- `media_asset_collection_len` (CHECK): `CHECK (((char_length(collection) >= 1) AND (char_length(collection) <= 60)))`
- `media_asset_dims_pos` (CHECK): `CHECK ((((width IS NULL) OR (width > 0)) AND ((height IS NULL) OR (height > 0))))`
- `media_asset_kind_type` (CHECK): `CHECK ((((kind = 'result_video'::text) = (content_type = 'video/mp4'::text)) AND ((kind = 'frames_archive'::text) = (content_type = 'application/zip'::text))))`
- `media_asset_kind_valid` (CHECK): `CHECK ((kind = ANY (ARRAY['start_drawing'::text, 'end_drawing'::text, 'result_video'::text, 'frames_archive'::text, 'thumbnail'::text])))`
- `media_asset_sha256_fmt` (CHECK): `CHECK ((sha256 ~ '^[0-9a-f]{64}$'::text))`
- `media_asset_size_pos` (CHECK): `CHECK ((byte_size > 0))`
- `media_asset_title_len` (CHECK): `CHECK (((title IS NULL) OR ((char_length(title) >= 1) AND (char_length(title) <= 120))))`
- `media_asset_type_valid` (CHECK): `CHECK ((content_type = ANY (ARRAY['image/png'::text, 'image/jpeg'::text, 'video/mp4'::text, 'application/zip'::text])))`
- `media_asset_owner_id_fkey` (FK): `FOREIGN KEY (owner_id) REFERENCES app_user(id) ON DELETE RESTRICT  — silme: RESTRICT`
- `media_asset_pkey` (PK): `PRIMARY KEY (id)`
- `media_asset_id_owner_key` (UNIQUE): `UNIQUE (id, owner_id)`
- `media_asset_storage_key_key` (UNIQUE): `UNIQUE (storage_key)`

## `animation_job`

Üretim isteği, yaşam döngüsü ve kuyruk girişi (FR-04..FR-07, FR-09, FR-10).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK | İş kimliği. |
| `owner_id` | `uuid` | hayır |  | FK | İşin sahibi (değişmez). |
| `idempotency_key` | `uuid` | hayır |  |  | İstemcinin ürettiği gönderim anahtarı; (owner_id, key) benzersiz (değişmez). |
| `status` | `text` | hayır | `'queued'::text` |  | queued, running, done, failed, cancelled. |
| `command_text` | `text` | evet |  |  | İsteğe bağlı İngilizce komut; plan ile birlikte dolu/boş (değişmez). |
| `plan` | `jsonb` | evet |  |  | Onaylanmış hareket planı (JSON nesnesi) (değişmez). |
| `plan_schema_version` | `smallint` | evet |  |  | Plan JSON şema sürümü (değişmez). |
| `plan_approved_at` | `timestamp with time zone` | evet |  |  | Kullanıcının planı onayladığı an (değişmez). |
| `seed` | `bigint` | hayır |  |  | Üretim tohumu (değişmez). |
| `inference_params` | `jsonb` | hayır | `'{}'::jsonb` |  | Üretimde kullanılan çıkarım parametreleri anlık görüntüsü (değişmez). |
| `start_asset_id` | `uuid` | hayır |  | FK | Başlangıç çizimi (aynı sahibe ait; değişmez). |
| `end_asset_id` | `uuid` | hayır |  | FK | Bitiş çizimi (aynı sahibe ait; değişmez). |
| `thumbnail_asset_id` | `uuid` | evet |  | FK | İsteğe bağlı küçük resim varlığı. |
| `video_asset_id` | `uuid` | evet |  | FK | Sonuç MP4; yalnız done durumunda dolu. |
| `frames_asset_id` | `uuid` | evet |  | FK | Üretilen ara karelerin tek arşivi (ZIP, PNG kareleri; karar D-09); yalnız done durumunda dolu. |
| `frame_count` | `smallint` | evet |  |  | Arşivdeki kare sayısı (2..16; ilk ve son kare girdi çizimleridir); yalnız done durumunda dolu. |
| `model_version_id` | `uuid` | evet |  | FK | İşçinin kapma anında kaydettiği model sürümü. |
| `locked_by` | `text` | evet |  |  | Kapan işçi örneği etiketi. |
| `heartbeat_at` | `timestamp with time zone` | evet |  |  | İşçinin son canlılık işareti (running iken). |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  | Gönderim zamanı (UTC). |
| `started_at` | `timestamp with time zone` | evet |  |  | Kapma zamanı (UTC). |
| `finished_at` | `timestamp with time zone` | evet |  |  | Terminal duruma geçiş zamanı (UTC). |
| `error_code` | `text` | evet |  |  | Makine okunur hata kodu; yalnız failed durumunda. |
| `error_message` | `text` | evet |  |  | Kullanıcıya gösterilebilir hata iletisi; yalnız failed durumunda. |
| `style` | `text` | hayır | `'real'::text` |  | Kullanıcının seçtiği çizim stili; işçi kareleri bu stilde verir. |

**Kısıtlar:**

- `animation_job_command_len` (CHECK): `CHECK (((command_text IS NULL) OR ((char_length(command_text) >= 1) AND (char_length(command_text) <= 1000))))`
- `animation_job_finished_after_started` (CHECK): `CHECK (((finished_at IS NULL) OR (finished_at >= COALESCE(started_at, created_at))))`
- `animation_job_frame_count_range` (CHECK): `CHECK (((frame_count IS NULL) OR ((frame_count >= 2) AND (frame_count <= 16))))`
- `animation_job_frames_pair` (CHECK): `CHECK (((frames_asset_id IS NULL) = (frame_count IS NULL)))`
- `animation_job_inputs_distinct` (CHECK): `CHECK ((start_asset_id <> end_asset_id))`
- `animation_job_params_object` (CHECK): `CHECK ((jsonb_typeof(inference_params) = 'object'::text))`
- `animation_job_plan_group` (CHECK): `CHECK ((((command_text IS NULL) = (plan IS NULL)) AND ((plan IS NULL) = (plan_approved_at IS NULL)) AND ((plan IS NULL) = (plan_schema_version IS NULL))))`
- `animation_job_plan_object` (CHECK): `CHECK (((plan IS NULL) OR (jsonb_typeof(plan) = 'object'::text)))`
- `animation_job_started_after_created` (CHECK): `CHECK (((started_at IS NULL) OR (started_at >= created_at)))`
- `animation_job_state_cancelled` (CHECK): `CHECK (((status <> 'cancelled'::text) OR ((finished_at IS NOT NULL) AND (video_asset_id IS NULL) AND (frames_asset_id IS NULL) AND (error_code IS NULL))))`
- `animation_job_state_done` (CHECK): `CHECK (((status <> 'done'::text) OR ((started_at IS NOT NULL) AND (finished_at IS NOT NULL) AND (video_asset_id IS NOT NULL) AND (frames_asset_id IS NOT NULL) AND (model_version_id IS NOT NULL) AND (error_code IS NULL))))`
- `animation_job_state_failed` (CHECK): `CHECK (((status <> 'failed'::text) OR ((finished_at IS NOT NULL) AND (video_asset_id IS NULL) AND (frames_asset_id IS NULL) AND (error_code IS NOT NULL) AND (error_message IS NOT NULL))))`
- `animation_job_state_queued` (CHECK): `CHECK (((status <> 'queued'::text) OR ((started_at IS NULL) AND (finished_at IS NULL) AND (video_asset_id IS NULL) AND (frames_asset_id IS NULL) AND (locked_by IS NULL))))`
- `animation_job_state_running` (CHECK): `CHECK (((status <> 'running'::text) OR ((started_at IS NOT NULL) AND (finished_at IS NULL) AND (video_asset_id IS NULL) AND (frames_asset_id IS NULL) AND (locked_by IS NOT NULL) AND (heartbeat_at IS NOT NULL) AND (model_version_id IS NOT NULL))))`
- `animation_job_status_valid` (CHECK): `CHECK ((status = ANY (ARRAY['queued'::text, 'running'::text, 'done'::text, 'failed'::text, 'cancelled'::text])))`
- `animation_job_style_valid` (CHECK): `CHECK ((style = ANY (ARRAY['real'::text, 'sketch'::text, 'ink'::text, 'watercolour'::text, 'gouache'::text, 'cartoon'::text])))`
- `animation_job_end_asset_fk` (FK): `FOREIGN KEY (end_asset_id, owner_id) REFERENCES media_asset(id, owner_id)  — silme: NO ACTION`
- `animation_job_frames_asset_fk` (FK): `FOREIGN KEY (frames_asset_id, owner_id) REFERENCES media_asset(id, owner_id)  — silme: NO ACTION`
- `animation_job_model_version_id_fkey` (FK): `FOREIGN KEY (model_version_id) REFERENCES model_version(id) ON DELETE RESTRICT  — silme: RESTRICT`
- `animation_job_owner_id_fkey` (FK): `FOREIGN KEY (owner_id) REFERENCES app_user(id) ON DELETE RESTRICT  — silme: RESTRICT`
- `animation_job_start_asset_fk` (FK): `FOREIGN KEY (start_asset_id, owner_id) REFERENCES media_asset(id, owner_id)  — silme: NO ACTION`
- `animation_job_thumb_asset_fk` (FK): `FOREIGN KEY (thumbnail_asset_id, owner_id) REFERENCES media_asset(id, owner_id)  — silme: NO ACTION`
- `animation_job_video_asset_fk` (FK): `FOREIGN KEY (video_asset_id, owner_id) REFERENCES media_asset(id, owner_id)  — silme: NO ACTION`
- `animation_job_pkey` (PK): `PRIMARY KEY (id)`

## `credit_entry`

Kredi defteri: her yükleme, harcama ve iade bir satırdır; bakiye toplamdır.

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `delta` | `integer` | hayır |  |  |  |
| `reason` | `text` | hayır |  |  |  |
| `job_id` | `uuid` | evet |  | FK |  |
| `reference` | `text` | evet |  |  |  |
| `created_at` | `timestamp with time zone` | hayır | `clock_timestamp()` |  |  |

**Kısıtlar:**

- `credit_entry_reason_valid` (CHECK): `CHECK ((reason = ANY (ARRAY['welcome'::text, 'subscription'::text, 'top_up'::text, 'picture'::text, 'generation'::text, 'refund'::text, 'adjustment'::text])))`
- `credit_entry_reference_len` (CHECK): `CHECK (((char_length(reference) >= 1) AND (char_length(reference) <= 200)))`
- `credit_entry_sign` (CHECK): `CHECK (((delta <> 0) AND ((reason <> ALL (ARRAY['picture'::text, 'generation'::text])) OR (delta < 0)) AND ((reason <> ALL (ARRAY['welcome'::text, 'subscription'::text, 'top_up'::text, 'refund'::text])) OR (delta > 0))))`
- `credit_entry_job_id_fkey` (FK): `FOREIGN KEY (job_id) REFERENCES animation_job(id) ON DELETE SET NULL  — silme: SET NULL`
- `credit_entry_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `credit_entry_pkey` (PK): `PRIMARY KEY (id)`

## `drawing_project`

Katmanlı çizim projesi (FR-33).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK |  |
| `owner_id` | `uuid` | hayır |  | FK |  |
| `title` | `text` | hayır |  |  |  |
| `width` | `integer` | hayır |  |  |  |
| `height` | `integer` | hayır |  |  |  |
| `version` | `integer` | hayır | `0` |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |
| `updated_at` | `timestamp with time zone` | hayır | `now()` |  |  |
| `trashed_at` | `timestamp with time zone` | evet |  |  |  |

**Kısıtlar:**

- `drawing_project_size` (CHECK): `CHECK ((((width >= 256) AND (width <= 4096)) AND ((height >= 256) AND (height <= 4096))))`
- `drawing_project_title_len` (CHECK): `CHECK (((char_length(title) >= 1) AND (char_length(title) <= 120)))`
- `drawing_project_owner_id_fkey` (FK): `FOREIGN KEY (owner_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `drawing_project_pkey` (PK): `PRIMARY KEY (id)`

## `drawing_version`

Projenin kaydedilmiş sürümü; dosyalar medya deposundadır.

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `project_id` | `uuid` | hayır |  | PK, FK |  |
| `number` | `integer` | hayır |  | PK |  |
| `storage_key` | `text` | hayır |  | UQ |  |
| `preview_key` | `text` | hayır |  | UQ |  |
| `byte_size` | `bigint` | hayır |  |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |

**Kısıtlar:**

- `drawing_version_byte_size_check` (CHECK): `CHECK ((byte_size > 0))`
- `drawing_version_project_id_fkey` (FK): `FOREIGN KEY (project_id) REFERENCES drawing_project(id) ON DELETE CASCADE  — silme: CASCADE`
- `drawing_version_pkey` (PK): `PRIMARY KEY (project_id, number)`
- `drawing_version_preview_key_key` (UNIQUE): `UNIQUE (preview_key)`
- `drawing_version_storage_key_key` (UNIQUE): `UNIQUE (storage_key)`

## `email_token`

E-posta doğrulama ve değiştirme bağlantısı; yalnız özet saklanır (FR-13, FR-16).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `token_hash` | `bytea` | hayır |  | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `purpose` | `text` | hayır |  |  |  |
| `email` | `text` | hayır |  |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |
| `expires_at` | `timestamp with time zone` | hayır |  |  |  |

**Kısıtlar:**

- `email_token_hash_len` (CHECK): `CHECK ((octet_length(token_hash) = 32))`
- `email_token_purpose_valid` (CHECK): `CHECK ((purpose = ANY (ARRAY['verify'::text, 'change'::text])))`
- `email_token_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `email_token_pkey` (PK): `PRIMARY KEY (token_hash)`
- `email_token_user_purpose_key` (UNIQUE): `UNIQUE (user_id, purpose)`

## `identity`

Dış sağlayıcı kimliği: Google veya GitHub (FR-14, FR-15).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `provider` | `text` | hayır |  |  |  |
| `subject` | `text` | hayır |  |  |  |
| `email` | `text` | hayır |  |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |

**Kısıtlar:**

- `identity_provider_valid` (CHECK): `CHECK ((provider = ANY (ARRAY['google'::text, 'github'::text])))`
- `identity_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `identity_pkey` (PK): `PRIMARY KEY (id)`
- `identity_subject_key` (UNIQUE): `UNIQUE (provider, subject)`
- `identity_user_provider_key` (UNIQUE): `UNIQUE (user_id, provider)`

## `login_challenge`

Birinci adımı geçmiş, ikinci adımı bekleyen giriş.

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `token_hash` | `bytea` | hayır |  | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `method` | `text` | hayır |  |  |  |
| `attempts` | `smallint` | hayır | `0` |  |  |
| `expires_at` | `timestamp with time zone` | hayır |  |  |  |

**Kısıtlar:**

- `login_challenge_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `login_challenge_pkey` (PK): `PRIMARY KEY (token_hash)`

## `mfa_method`

İki adımlı doğrulama yöntemi; TOTP sırrı şifrelidir (FR-17, FR-18).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `user_id` | `uuid` | hayır |  | PK, FK |  |
| `kind` | `text` | hayır |  | PK |  |
| `secret` | `bytea` | evet |  |  |  |
| `confirmed_at` | `timestamp with time zone` | evet |  |  |  |
| `last_step` | `bigint` | hayır | `0` |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |

**Kısıtlar:**

- `mfa_method_kind_valid` (CHECK): `CHECK ((kind = ANY (ARRAY['totp'::text, 'email'::text, 'sms'::text])))`
- `mfa_method_secret` (CHECK): `CHECK (((kind = 'totp'::text) = (secret IS NOT NULL)))`
- `mfa_method_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `mfa_method_pkey` (PK): `PRIMARY KEY (user_id, kind)`

## `notification`

Biten ve başarısız üretim bildirimi (FR-37).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `job_id` | `uuid` | evet |  | FK |  |
| `kind` | `text` | hayır |  |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |
| `read_at` | `timestamp with time zone` | evet |  |  |  |
| `mailed_at` | `timestamp with time zone` | evet |  |  |  |

**Kısıtlar:**

- `notification_kind_valid` (CHECK): `CHECK ((kind = ANY (ARRAY['job_done'::text, 'job_failed'::text])))`
- `notification_job_id_fkey` (FK): `FOREIGN KEY (job_id) REFERENCES animation_job(id) ON DELETE CASCADE  — silme: CASCADE`
- `notification_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `notification_pkey` (PK): `PRIMARY KEY (id)`

## `oauth_signup`

Sağlayıcıdan ilk kez gelen kişinin onay bekleyen, kısa ömürlü kaydı; onaylanmadan hesap açılmaz (FR-14).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `token_hash` | `bytea` | hayır |  | PK |  |
| `provider` | `text` | hayır |  |  |  |
| `subject` | `text` | hayır |  |  |  |
| `email` | `text` | hayır |  |  |  |
| `name` | `text` | evet |  |  |  |
| `expires_at` | `timestamp with time zone` | hayır |  |  |  |

**Kısıtlar:**

- `oauth_signup_provider_valid` (CHECK): `CHECK ((provider = ANY (ARRAY['google'::text, 'github'::text])))`
- `oauth_signup_token_hash_len` (CHECK): `CHECK ((octet_length(token_hash) = 32))`
- `oauth_signup_pkey` (PK): `PRIMARY KEY (token_hash)`

## `oauth_state`

Tek kullanımlık OAuth state ve PKCE doğrulayıcısı.

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `state_hash` | `bytea` | hayır |  | PK |  |
| `nonce_hash` | `bytea` | hayır |  |  |  |
| `provider` | `text` | hayır |  |  |  |
| `verifier` | `text` | hayır |  |  |  |
| `link_user` | `uuid` | evet |  | FK |  |
| `expires_at` | `timestamp with time zone` | hayır |  |  |  |

**Kısıtlar:**

- `oauth_state_link_user_fkey` (FK): `FOREIGN KEY (link_user) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `oauth_state_pkey` (PK): `PRIMARY KEY (state_hash)`

## `one_time_code`

Kısa ömürlü sayısal kod; anahtarlı özeti saklanır.

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `user_id` | `uuid` | hayır |  | PK, FK |  |
| `purpose` | `text` | hayır |  | PK |  |
| `target` | `text` | hayır |  |  |  |
| `code_hash` | `bytea` | hayır |  |  |  |
| `attempts` | `smallint` | hayır | `0` |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |
| `expires_at` | `timestamp with time zone` | hayır |  |  |  |

**Kısıtlar:**

- `one_time_code_purpose_valid` (CHECK): `CHECK ((purpose = ANY (ARRAY['mfa_email'::text, 'mfa_sms'::text, 'phone'::text, 'reauth'::text])))`
- `one_time_code_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `one_time_code_pkey` (PK): `PRIMARY KEY (user_id, purpose)`

## `password_reset`

Tek kullanımlık parola sıfırlama isteği (FR-01, NFR-01).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK | İstek kimliği. |
| `user_id` | `uuid` | hayır |  | FK | Parolası sıfırlanacak hesap. |
| `token_hash` | `bytea` | hayır |  | UQ | Ham belirtecin SHA-256 özeti (32 bayt); ham belirteç saklanmaz. |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  | İstek zamanı (UTC). |
| `expires_at` | `timestamp with time zone` | hayır |  |  | Bağlantının bitiş zamanı (UTC). |
| `used_at` | `timestamp with time zone` | evet |  |  | Kullanıldığı an; boşsa kullanılmamış. |

**Kısıtlar:**

- `password_reset_expiry` (CHECK): `CHECK ((expires_at > created_at))`
- `password_reset_token_hash_len` (CHECK): `CHECK ((octet_length(token_hash) = 32))`
- `password_reset_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `password_reset_pkey` (PK): `PRIMARY KEY (id)`
- `password_reset_token_hash_key` (UNIQUE): `UNIQUE (token_hash)`

## `rate_limit`

Sabit pencereli istek sayacı (NFR-08).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `key` | `text` | hayır |  | PK |  |
| `window_start` | `timestamp with time zone` | hayır |  |  |  |
| `hits` | `integer` | hayır |  |  |  |

**Kısıtlar:**

- `rate_limit_pkey` (PK): `PRIMARY KEY (key)`

## `recovery_code`

Tek kullanımlık kurtarma kodu özeti (FR-19).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `code_hash` | `bytea` | hayır |  | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `used_at` | `timestamp with time zone` | evet |  |  |  |

**Kısıtlar:**

- `recovery_code_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `recovery_code_pkey` (PK): `PRIMARY KEY (code_hash)`

## `security_event`

Kullanıcıya gösterilen güvenlik geçmişi (FR-21).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `id` | `uuid` | hayır | `gen_random_uuid()` | PK |  |
| `user_id` | `uuid` | hayır |  | FK |  |
| `kind` | `text` | hayır |  |  |  |
| `detail` | `text` | evet |  |  |  |
| `ip` | `text` | evet |  |  |  |
| `user_agent` | `text` | evet |  |  |  |
| `created_at` | `timestamp with time zone` | hayır | `now()` |  |  |

**Kısıtlar:**

- `security_event_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `security_event_pkey` (PK): `PRIMARY KEY (id)`

## `subscription`

Aylık üyelik; şimdilik yalnız deneme kipi (provider = test).

| Sütun | Tip | Null | Varsayılan | Anahtar | Açıklama |
| --- | --- | --- | --- | --- | --- |
| `user_id` | `uuid` | hayır |  | PK, FK |  |
| `plan` | `text` | hayır |  |  |  |
| `status` | `text` | hayır |  |  |  |
| `provider` | `text` | hayır |  |  |  |
| `provider_ref` | `text` | evet |  |  |  |
| `started_at` | `timestamp with time zone` | hayır | `clock_timestamp()` |  |  |
| `current_period_end` | `timestamp with time zone` | hayır |  |  |  |
| `cancelled_at` | `timestamp with time zone` | evet |  |  |  |

**Kısıtlar:**

- `subscription_cancel_group` (CHECK): `CHECK (((status = 'cancelled'::text) = (cancelled_at IS NOT NULL)))`
- `subscription_period` (CHECK): `CHECK ((current_period_end > started_at))`
- `subscription_plan_valid` (CHECK): `CHECK ((plan = 'monthly'::text))`
- `subscription_provider_valid` (CHECK): `CHECK ((provider = 'test'::text))`
- `subscription_status_valid` (CHECK): `CHECK ((status = ANY (ARRAY['active'::text, 'cancelled'::text])))`
- `subscription_user_id_fkey` (FK): `FOREIGN KEY (user_id) REFERENCES app_user(id) ON DELETE CASCADE  — silme: CASCADE`
- `subscription_pkey` (PK): `PRIMARY KEY (user_id)`

## Yetkiler (rol × tablo)

Roller `NOLOGIN` grup rolleridir; giriş hesapları dağıtımda üye yapılır. UPDATE yalnız listelenen sütunlarda.

| Rol | Tablo | Tablo yetkileri | Sütun düzeyi UPDATE |
| --- | --- | --- | --- |
| `cue_api` | `app_user` | INSERT, SELECT | `email`, `password_hash`, `display_name`, `email_verified_at`, `username`, `bio`, `avatar_key`, `phone`, `preferences`, `deletion_requested_at` |
| `cue_api` | `auth_session` | DELETE, INSERT, SELECT | `last_seen_at`, `authenticated_at` |
| `cue_api` | `model_version` | SELECT | — |
| `cue_api` | `media_asset` | DELETE, INSERT, SELECT | `title`, `favourite`, `collection`, `trashed_at` |
| `cue_api` | `animation_job` | DELETE, INSERT, SELECT | `status`, `finished_at` |
| `cue_api` | `credit_entry` | INSERT, SELECT | — |
| `cue_api` | `drawing_project` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `drawing_version` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `email_token` | DELETE, INSERT, SELECT | — |
| `cue_api` | `identity` | DELETE, INSERT, SELECT | — |
| `cue_api` | `login_challenge` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `mfa_method` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `notification` | SELECT | `read_at` |
| `cue_api` | `oauth_signup` | DELETE, INSERT, SELECT | — |
| `cue_api` | `oauth_state` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `one_time_code` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `password_reset` | DELETE, INSERT, SELECT | `used_at` |
| `cue_api` | `rate_limit` | DELETE, INSERT, SELECT, UPDATE | — |
| `cue_api` | `recovery_code` | DELETE, INSERT, SELECT | `used_at` |
| `cue_api` | `security_event` | INSERT, SELECT | — |
| `cue_api` | `subscription` | INSERT, SELECT | `status`, `current_period_end`, `cancelled_at` |
| `cue_worker` | `model_version` | SELECT | — |
| `cue_worker` | `media_asset` | INSERT, SELECT | — |
| `cue_worker` | `animation_job` | SELECT | `status`, `video_asset_id`, `frames_asset_id`, `frame_count`, `model_version_id`, `locked_by`, `heartbeat_at`, `started_at`, `finished_at`, `error_code`, `error_message` |
| `cue_maintenance` | `app_user` | DELETE | — |
| `cue_maintenance` | `auth_session` | DELETE, SELECT | — |
| `cue_maintenance` | `media_asset` | DELETE, SELECT | — |
| `cue_maintenance` | `animation_job` | DELETE, SELECT | `status`, `finished_at`, `error_code`, `error_message` |
| `cue_maintenance` | `credit_entry` | SELECT | — |
| `cue_maintenance` | `drawing_project` | DELETE, SELECT | — |
| `cue_maintenance` | `drawing_version` | DELETE, SELECT | — |
| `cue_maintenance` | `email_token` | DELETE, SELECT | — |
| `cue_maintenance` | `login_challenge` | DELETE, SELECT | — |
| `cue_maintenance` | `notification` | SELECT | `mailed_at` |
| `cue_maintenance` | `oauth_signup` | DELETE, SELECT | — |
| `cue_maintenance` | `oauth_state` | DELETE, SELECT | — |
| `cue_maintenance` | `one_time_code` | DELETE, SELECT | — |
| `cue_maintenance` | `password_reset` | DELETE, SELECT | — |
| `cue_maintenance` | `rate_limit` | DELETE, SELECT | — |
| `cue_maintenance` | `security_event` | DELETE, SELECT | — |
| `cue_maintenance` | `subscription` | SELECT | — |
