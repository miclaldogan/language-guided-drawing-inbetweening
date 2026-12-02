-- Cue 0003_account_and_drawings (UP): görünen ad, parola sıfırlama, çizim başlığı.

ALTER TABLE app_user ADD COLUMN display_name text,
    ADD CONSTRAINT app_user_display_name_len CHECK (display_name IS NULL OR char_length(display_name) BETWEEN 1 AND 80);

CREATE TABLE password_reset (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid        NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    token_hash bytea       NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    used_at    timestamptz,
    CONSTRAINT password_reset_token_hash_key UNIQUE (token_hash),
    CONSTRAINT password_reset_token_hash_len CHECK (octet_length(token_hash) = 32),
    CONSTRAINT password_reset_expiry CHECK (expires_at > created_at)
);
CREATE INDEX password_reset_user_id_idx ON password_reset (user_id);

ALTER TABLE media_asset ADD COLUMN title text,
    ADD CONSTRAINT media_asset_title_len CHECK (title IS NULL OR char_length(title) BETWEEN 1 AND 120);
CREATE INDEX media_asset_owner_created_idx ON media_asset (owner_id, created_at DESC)
    WHERE kind IN ('start_drawing', 'end_drawing');

REVOKE ALL ON password_reset FROM PUBLIC;
GRANT UPDATE (password_hash, display_name) ON app_user       TO cue_api;
GRANT SELECT, INSERT, DELETE               ON password_reset TO cue_api;
GRANT UPDATE (used_at)                     ON password_reset TO cue_api;
GRANT UPDATE (title)                       ON media_asset    TO cue_api;
GRANT SELECT, DELETE                       ON password_reset TO cue_maintenance;

COMMENT ON TABLE  password_reset            IS 'Tek kullanımlık parola sıfırlama isteği (FR-01, NFR-01).';
COMMENT ON COLUMN password_reset.id         IS 'İstek kimliği.';
COMMENT ON COLUMN password_reset.user_id    IS 'Parolası sıfırlanacak hesap.';
COMMENT ON COLUMN password_reset.token_hash IS 'Ham belirtecin SHA-256 özeti (32 bayt); ham belirteç saklanmaz.';
COMMENT ON COLUMN password_reset.created_at IS 'İstek zamanı (UTC).';
COMMENT ON COLUMN password_reset.expires_at IS 'Bağlantının bitiş zamanı (UTC).';
COMMENT ON COLUMN password_reset.used_at    IS 'Kullanıldığı an; boşsa kullanılmamış.';
COMMENT ON COLUMN app_user.display_name     IS 'Arayüzde gösterilen ad (isteğe bağlı).';
COMMENT ON COLUMN media_asset.title         IS 'Kullanıcının çizime verdiği ad (isteğe bağlı).';
