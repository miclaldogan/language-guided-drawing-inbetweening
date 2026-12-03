-- Cue 0005_sign_up_consent (DOWN). Koşul kabul zamanları silinir.
DROP TABLE oauth_signup;
ALTER TABLE app_user DROP COLUMN terms_accepted_at;
