-- Cue 0003_account_and_drawings (DOWN)
REVOKE UPDATE (password_hash, display_name) ON app_user FROM cue_api;
REVOKE UPDATE (title) ON media_asset FROM cue_api;
DROP INDEX media_asset_owner_created_idx;
ALTER TABLE media_asset DROP COLUMN title;
DROP TABLE password_reset;
ALTER TABLE app_user DROP COLUMN display_name;
