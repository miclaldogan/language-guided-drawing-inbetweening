-- Cue 0006_credits_and_styles (DOWN). Kredi defteri, üyelikler ve iş stilleri silinir.
DROP TRIGGER animation_job_refund ON animation_job;
DROP FUNCTION refund_unfinished_job();
DROP TRIGGER app_user_welcome_credits ON app_user;
DROP FUNCTION grant_welcome_credits();
DROP TABLE subscription;
DROP TABLE credit_entry;
ALTER TABLE animation_job DROP COLUMN style;
