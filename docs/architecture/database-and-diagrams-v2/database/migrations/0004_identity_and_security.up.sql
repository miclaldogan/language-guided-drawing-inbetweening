-- Cue 0004_identity_and_security (UP): kimlikler, iki adımlı doğrulama, tercihler, bildirim, çizim projeleri.

ALTER TABLE app_user ALTER COLUMN password_hash DROP NOT NULL,
    ADD COLUMN email_verified_at     timestamptz,
    ADD COLUMN username              text,
    ADD COLUMN bio                   text,
    ADD COLUMN avatar_key            text,
    ADD COLUMN phone                 text,
    ADD COLUMN preferences           jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN deletion_requested_at timestamptz,
    ADD CONSTRAINT app_user_username_key UNIQUE (username),
    ADD CONSTRAINT app_user_username_fmt CHECK (username ~ '^[a-z0-9_]{3,30}$'),
    ADD CONSTRAINT app_user_bio_len      CHECK (char_length(bio) <= 280),
    ADD CONSTRAINT app_user_phone_fmt    CHECK (phone ~ '^\+[1-9][0-9]{7,14}$'),
    ADD CONSTRAINT app_user_prefs_object CHECK (jsonb_typeof(preferences) = 'object');

ALTER TABLE auth_session
    ADD COLUMN user_agent       text,
    ADD COLUMN ip               text,
    ADD COLUMN authenticated_at timestamptz NOT NULL DEFAULT now();

CREATE TABLE identity (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    provider   text        NOT NULL,
    subject    text        NOT NULL,
    email      text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT identity_provider_valid  CHECK (provider IN ('google', 'github')),
    CONSTRAINT identity_subject_key     UNIQUE (provider, subject),
    CONSTRAINT identity_user_provider_key UNIQUE (user_id, provider)
);

CREATE TABLE email_token (
    token_hash bytea       PRIMARY KEY,
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    purpose    text        NOT NULL,
    email      text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CONSTRAINT email_token_purpose_valid CHECK (purpose IN ('verify', 'change')),
    CONSTRAINT email_token_hash_len CHECK (octet_length(token_hash) = 32),
    CONSTRAINT email_token_user_purpose_key UNIQUE (user_id, purpose)
);

CREATE TABLE mfa_method (
    user_id      uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    kind         text        NOT NULL,
    secret       bytea,
    confirmed_at timestamptz,
    last_step    bigint      NOT NULL DEFAULT 0,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, kind),
    CONSTRAINT mfa_method_kind_valid CHECK (kind IN ('totp', 'email', 'sms')),
    CONSTRAINT mfa_method_secret CHECK ((kind = 'totp') = (secret IS NOT NULL))
);

CREATE TABLE one_time_code (
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    purpose    text        NOT NULL,
    target     text        NOT NULL,
    code_hash  bytea       NOT NULL,
    attempts   smallint    NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (user_id, purpose),
    CONSTRAINT one_time_code_purpose_valid CHECK (purpose IN ('mfa_email', 'mfa_sms', 'phone', 'reauth'))
);

CREATE TABLE recovery_code (
    code_hash bytea       PRIMARY KEY,
    user_id   uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    used_at   timestamptz
);
CREATE INDEX recovery_code_user_id_idx ON recovery_code (user_id);

CREATE TABLE login_challenge (
    token_hash bytea       PRIMARY KEY,
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    method     text        NOT NULL,
    attempts   smallint    NOT NULL DEFAULT 0,
    expires_at timestamptz NOT NULL
);
CREATE INDEX login_challenge_user_id_idx ON login_challenge (user_id);

CREATE TABLE oauth_state (
    state_hash bytea       PRIMARY KEY,
    nonce_hash bytea       NOT NULL,
    provider   text        NOT NULL,
    verifier   text        NOT NULL,
    link_user  uuid        REFERENCES app_user (id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

CREATE TABLE security_event (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    kind       text        NOT NULL,
    detail     text,
    ip         text,
    user_agent text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX security_event_user_idx ON security_event (user_id, created_at DESC);

CREATE TABLE rate_limit (
    key          text        PRIMARY KEY,
    window_start timestamptz NOT NULL,
    hits         integer     NOT NULL
);

CREATE TABLE notification (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    job_id     uuid        REFERENCES animation_job (id) ON DELETE CASCADE,
    kind       text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at    timestamptz,
    mailed_at  timestamptz,
    CONSTRAINT notification_kind_valid CHECK (kind IN ('job_done', 'job_failed'))
);
CREATE INDEX notification_user_idx ON notification (user_id, created_at DESC);
CREATE INDEX notification_job_idx  ON notification (job_id);

-- Her durum geçişini tek yerden yakalar; işçi ve bakım kodunun ayrıca yazmasına gerek kalmaz.
CREATE FUNCTION notify_job_finished() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
    INSERT INTO public.notification (user_id, job_id, kind)
    VALUES (NEW.owner_id, NEW.id, CASE NEW.status WHEN 'done' THEN 'job_done' ELSE 'job_failed' END);
    RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION notify_job_finished() FROM PUBLIC;
CREATE TRIGGER animation_job_notify AFTER UPDATE OF status ON animation_job
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('done', 'failed'))
    EXECUTE FUNCTION notify_job_finished();

ALTER TABLE media_asset
    ADD COLUMN favourite  boolean NOT NULL DEFAULT false,
    ADD COLUMN collection text,
    ADD COLUMN trashed_at timestamptz,
    ADD CONSTRAINT media_asset_collection_len CHECK (char_length(collection) BETWEEN 1 AND 60);

CREATE TABLE drawing_project (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id   uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    title      text        NOT NULL,
    width      integer     NOT NULL,
    height     integer     NOT NULL,
    version    integer     NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    trashed_at timestamptz,
    CONSTRAINT drawing_project_title_len CHECK (char_length(title) BETWEEN 1 AND 120),
    CONSTRAINT drawing_project_size CHECK (width BETWEEN 256 AND 4096 AND height BETWEEN 256 AND 4096)
);
CREATE INDEX drawing_project_owner_idx ON drawing_project (owner_id, updated_at DESC);

CREATE TABLE drawing_version (
    project_id  uuid        NOT NULL REFERENCES drawing_project (id) ON DELETE CASCADE,
    number      integer     NOT NULL,
    storage_key text        NOT NULL UNIQUE,
    preview_key text        NOT NULL UNIQUE,
    byte_size   bigint      NOT NULL CHECK (byte_size > 0),
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, number)
);

REVOKE ALL ON identity, email_token, mfa_method, one_time_code, recovery_code, login_challenge, oauth_state,
    security_event, rate_limit, notification, drawing_project, drawing_version FROM PUBLIC;
GRANT UPDATE (email, email_verified_at, username, bio, avatar_key, phone, preferences, deletion_requested_at)
    ON app_user TO cue_api;
GRANT UPDATE (authenticated_at) ON auth_session TO cue_api;
GRANT SELECT, INSERT, DELETE ON identity, email_token, recovery_code TO cue_api;
GRANT UPDATE (used_at) ON recovery_code TO cue_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON mfa_method, one_time_code, login_challenge, oauth_state, rate_limit,
    drawing_project, drawing_version TO cue_api;
GRANT SELECT, INSERT ON security_event TO cue_api;
GRANT SELECT ON notification TO cue_api;
GRANT UPDATE (read_at) ON notification TO cue_api;
GRANT UPDATE (favourite, collection, trashed_at) ON media_asset TO cue_api;

GRANT SELECT (id, email, email_verified_at, display_name, preferences, avatar_key, deletion_requested_at), DELETE
    ON app_user TO cue_maintenance;
GRANT SELECT, DELETE ON email_token, one_time_code, login_challenge, oauth_state, rate_limit, security_event,
    drawing_project, drawing_version TO cue_maintenance;
GRANT DELETE ON animation_job TO cue_maintenance;
GRANT SELECT ON notification TO cue_maintenance;
GRANT UPDATE (mailed_at) ON notification TO cue_maintenance;

COMMENT ON TABLE identity        IS 'Dış sağlayıcı kimliği: Google veya GitHub (FR-14, FR-15).';
COMMENT ON TABLE email_token     IS 'E-posta doğrulama ve değiştirme bağlantısı; yalnız özet saklanır (FR-13, FR-16).';
COMMENT ON TABLE mfa_method      IS 'İki adımlı doğrulama yöntemi; TOTP sırrı şifrelidir (FR-17, FR-18).';
COMMENT ON TABLE one_time_code   IS 'Kısa ömürlü sayısal kod; anahtarlı özeti saklanır.';
COMMENT ON TABLE recovery_code   IS 'Tek kullanımlık kurtarma kodu özeti (FR-19).';
COMMENT ON TABLE login_challenge IS 'Birinci adımı geçmiş, ikinci adımı bekleyen giriş.';
COMMENT ON TABLE oauth_state     IS 'Tek kullanımlık OAuth state ve PKCE doğrulayıcısı.';
COMMENT ON TABLE security_event  IS 'Kullanıcıya gösterilen güvenlik geçmişi (FR-21).';
COMMENT ON TABLE rate_limit      IS 'Sabit pencereli istek sayacı (NFR-08).';
COMMENT ON TABLE notification    IS 'Biten ve başarısız üretim bildirimi (FR-37).';
COMMENT ON TABLE drawing_project IS 'Katmanlı çizim projesi (FR-33).';
COMMENT ON TABLE drawing_version IS 'Projenin kaydedilmiş sürümü; dosyalar medya deposundadır.';
