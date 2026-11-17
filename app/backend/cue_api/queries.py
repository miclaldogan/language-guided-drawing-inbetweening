"""SQL used by the API role. Mirrors the validated forms in ``database/validation/ops.py``.

Timestamps use ``clock_timestamp()``, not ``now()``: ``now()`` is the transaction start time
and can precede a concurrent writer's value (finding F-01).
"""

INSERT_USER = "INSERT INTO app_user (email, password_hash) VALUES (%s, %s) RETURNING id, email"
USER_BY_EMAIL = "SELECT id, email, password_hash FROM app_user WHERE email = %s"

INSERT_SESSION = """
INSERT INTO auth_session (user_id, token_hash, expires_at)
VALUES (%s, %s, clock_timestamp() + make_interval(hours => %s))
"""
SESSION_USER = """
SELECT u.id, u.email, s.id AS session_id,
       s.last_seen_at < clock_timestamp() - make_interval(secs => %s) AS stale
FROM   auth_session s JOIN app_user u ON u.id = s.user_id
WHERE  s.token_hash = %s AND s.expires_at > clock_timestamp()
"""
TOUCH_SESSION = "UPDATE auth_session SET last_seen_at = clock_timestamp() WHERE id = %s"
DELETE_SESSION = "DELETE FROM auth_session WHERE token_hash = %s"

INSERT_ASSET = """
INSERT INTO media_asset (owner_id, kind, storage_key, content_type, byte_size, width, height,
                         sha256)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
RETURNING id, kind, content_type, byte_size, width, height, created_at
"""
ASSET = """
SELECT id, kind, storage_key, content_type, byte_size, width, height, created_at
FROM   media_asset WHERE id = %s AND owner_id = %s
"""
ASSET_IN_USE = """
SELECT EXISTS (SELECT 1 FROM animation_job WHERE start_asset_id = %(id)s)
    OR EXISTS (SELECT 1 FROM animation_job WHERE end_asset_id = %(id)s) AS in_use
"""
DELETE_INPUT_ASSET = """
DELETE FROM media_asset a
WHERE  a.id = %(id)s AND a.owner_id = %(owner)s AND a.kind IN ('start_drawing', 'end_drawing')
  AND  NOT EXISTS (SELECT 1 FROM animation_job j WHERE j.start_asset_id = a.id)
  AND  NOT EXISTS (SELECT 1 FROM animation_job j WHERE j.end_asset_id = a.id)
RETURNING storage_key
"""

# Idempotent submission (finding F-02): a transaction-level advisory lock on (owner, key)
# serialises retries, so ON CONFLICT is decided before the asset unique indexes can fire.
SUBMIT_LOCK = "SELECT pg_advisory_xact_lock(hashtextextended(%s::text || ':' || %s::text, 0))"
JOB_BY_KEY = "SELECT id FROM animation_job WHERE owner_id = %s AND idempotency_key = %s"
ACTIVE_JOB_COUNT = """
SELECT count(*) AS n FROM animation_job WHERE owner_id = %s AND status IN ('queued', 'running')
"""
ACTIVE_MODEL_DEFAULTS = "SELECT inference_defaults FROM model_version WHERE is_active"
INSERT_JOB = """
INSERT INTO animation_job (owner_id, idempotency_key, seed, inference_params,
                           start_asset_id, end_asset_id,
                           command_text, plan, plan_schema_version, plan_approved_at)
VALUES (%(owner)s, %(key)s, %(seed)s, %(params)s, %(start)s, %(end)s,
        %(command)s, %(plan)s, %(plan_version)s,
        CASE WHEN %(plan)s::jsonb IS NULL THEN NULL ELSE clock_timestamp() END)
ON CONFLICT (owner_id, idempotency_key) DO NOTHING
RETURNING id
"""

_JOB_COLUMNS = """
j.id, j.status, j.command_text, j.plan, j.plan_schema_version, j.seed, j.inference_params,
j.start_asset_id, j.end_asset_id, j.thumbnail_asset_id, j.frame_count,
j.created_at, j.started_at, j.finished_at, j.error_code, j.error_message,
m.name AS model_name, m.version_label AS model_version
"""
JOB = f"""
SELECT {_JOB_COLUMNS}
FROM   animation_job j LEFT JOIN model_version m ON m.id = j.model_version_id
WHERE  j.id = %s AND j.owner_id = %s
"""
# Keyset pagination on (created_at DESC, id DESC); served by animation_job_owner_created_idx.
JOBS_PAGE = f"""
SELECT {_JOB_COLUMNS}
FROM   animation_job j LEFT JOIN model_version m ON m.id = j.model_version_id
WHERE  j.owner_id = %(owner)s
  AND  (%(before_ts)s::timestamptz IS NULL
        OR (j.created_at, j.id) < (%(before_ts)s::timestamptz, %(before_id)s::uuid))
ORDER  BY j.created_at DESC, j.id DESC
LIMIT  %(limit)s
"""
JOB_STATUS = "SELECT status FROM animation_job WHERE id = %s AND owner_id = %s"
CANCEL_JOB = """
UPDATE animation_job SET status = 'cancelled', finished_at = clock_timestamp()
WHERE  id = %s AND owner_id = %s AND status IN ('queued', 'running')
"""
DELETE_JOB = """
DELETE FROM animation_job
WHERE  id = %s AND owner_id = %s AND status IN ('done', 'failed', 'cancelled')
RETURNING start_asset_id, end_asset_id, thumbnail_asset_id, video_asset_id, frames_asset_id
"""
DELETE_ASSETS = "DELETE FROM media_asset WHERE id = ANY(%s) RETURNING storage_key"
JOB_VIDEO = """
SELECT a.storage_key FROM animation_job j JOIN media_asset a ON a.id = j.video_asset_id
WHERE  j.id = %s AND j.owner_id = %s AND j.status = 'done'
"""
JOB_FRAMES = """
SELECT a.storage_key, j.frame_count
FROM   animation_job j JOIN media_asset a ON a.id = j.frames_asset_id
WHERE  j.id = %s AND j.owner_id = %s AND j.status = 'done'
"""
