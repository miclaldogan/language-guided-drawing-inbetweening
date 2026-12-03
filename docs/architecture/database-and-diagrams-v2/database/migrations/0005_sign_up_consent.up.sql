-- Cue 0005_sign_up_consent (UP): sağlayıcıdan gelen kişinin onay bekleyen kaydı ve koşul kabulü.

-- Eski hesaplarda NULL: kabul kaydedilmeden önce açılmışlardır.
ALTER TABLE app_user ADD COLUMN terms_accepted_at timestamptz;

CREATE TABLE oauth_signup (
    token_hash bytea       PRIMARY KEY,
    provider   text        NOT NULL,
    subject    text        NOT NULL,
    email      text        NOT NULL,
    name       text,
    expires_at timestamptz NOT NULL,
    CONSTRAINT oauth_signup_provider_valid CHECK (provider IN ('google', 'github')),
    CONSTRAINT oauth_signup_token_hash_len CHECK (octet_length(token_hash) = 32)
);

REVOKE ALL ON oauth_signup FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON oauth_signup TO cue_api;
GRANT SELECT, DELETE ON oauth_signup TO cue_maintenance;

COMMENT ON COLUMN app_user.terms_accepted_at IS 'Koşulların ve gizlilik bildiriminin kabul edildiği an (FR-14).';
COMMENT ON TABLE oauth_signup IS 'Sağlayıcıdan ilk kez gelen kişinin onay bekleyen, kısa ömürlü kaydı; onaylanmadan hesap açılmaz (FR-14).';
