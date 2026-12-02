-- Cue 0004_identity_and_security (DOWN). Parolasız hesap varsa geri alınamaz; önce parola atanmalıdır.
ALTER TABLE app_user ALTER COLUMN password_hash SET NOT NULL;
DROP TRIGGER animation_job_notify ON animation_job;
DROP FUNCTION notify_job_finished();
DROP TABLE drawing_version, drawing_project, notification, rate_limit, security_event, oauth_state,
    login_challenge, recovery_code, one_time_code, mfa_method, email_token, identity;
ALTER TABLE media_asset DROP COLUMN favourite, DROP COLUMN collection, DROP COLUMN trashed_at;
ALTER TABLE auth_session DROP COLUMN user_agent, DROP COLUMN ip, DROP COLUMN authenticated_at;
ALTER TABLE app_user DROP COLUMN email_verified_at, DROP COLUMN username, DROP COLUMN bio, DROP COLUMN avatar_key,
    DROP COLUMN phone, DROP COLUMN preferences, DROP COLUMN deletion_requested_at;
REVOKE DELETE ON animation_job FROM cue_maintenance;
REVOKE SELECT (id, email, display_name), DELETE ON app_user FROM cue_maintenance;
