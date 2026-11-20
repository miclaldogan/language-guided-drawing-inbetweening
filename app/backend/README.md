# Cue API

Backend skeleton for the Cue web studio (work package İP2.1): accounts and sessions, keyframe
uploads, generation jobs, results. It records and reports jobs; generation itself belongs to
the GPU worker, which claims queued jobs from the same PostgreSQL table and is not built yet.

- FastAPI, PostgreSQL 18 through `psycopg` 3, no ORM. The SQL in `cue_api/queries.py` mirrors
  the forms validated in [`database/validation`](../../docs/architecture/database-and-diagrams-v2/database/validation/).
- The schema is the one under
  [`database/migrations`](../../docs/architecture/database-and-diagrams-v2/database/migrations/);
  `python -m cue_api.migrate up` applies it and records versions in `schema_migration`.
- API reference: Swagger UI at `/api/docs`, committed document at
  [`docs/api/openapi.json`](../../docs/api/openapi.json).

## Endpoints

| Method and path | Purpose | Requirement |
| --- | --- | --- |
| `POST /api/auth/register`, `/login`, `/logout`, `GET /api/auth/me` | Account, session cookie | FR-01, NFR-01 |
| `POST /api/assets` | Upload a start or end drawing (PNG/JPEG, checked by decoding) | FR-03 |
| `GET /api/assets/{id}/content`, `DELETE /api/assets/{id}` | Preview or replace an upload | FR-02, FR-03 |
| `GET /api/plans/vocabulary`, `POST /api/plans/validate` | Motion vocabulary; rule-based plan check with reasons | FR-04, FR-05 |
| `POST /api/plans/preview` | English instruction to plan. **501 until the interpreter exists** | FR-05 |
| `POST /api/jobs` | Submit a generation (idempotent, `Idempotency-Key` header) | FR-05, FR-06, FR-10 |
| `GET /api/jobs`, `GET /api/jobs/{id}` | Library (newest first, keyset pages) and status | FR-07, FR-09, FR-10 |
| `POST /api/jobs/{id}/cancel`, `DELETE /api/jobs/{id}` | Cancel; delete a finished job with its files | FR-07, FR-09 |
| `GET /api/jobs/{id}/video`, `GET /api/jobs/{id}/frames/{n}` | MP4 (range requests, download) and single frames | FR-08 |
| `GET /api/health` | Database and media store readiness | – |

Every error has the shape `{"error": {"code", "message", "details"}}`. A resource that belongs
to another user answers `404`, exactly like a missing one.

## Security choices

- Passwords: Argon2id. Sessions: random 256-bit token in an `HttpOnly`, `SameSite=Lax` cookie
  (`Secure` unless `CUE_COOKIE_SECURE=false`); only the SHA-256 digest is stored.
- The API connects as a login that is a member of `cue_api` only. It cannot alter the schema,
  delete accounts, register model versions or edit a job beyond cancelling it; a test asserts
  this against the real role.
- State-changing requests with a foreign `Origin` are refused (`403`).
- Uploads are decoded with Pillow; the declared file name and content type are ignored.

## Run the tests

```bash
uv pip install -e . -e 'app/backend[dev]'
cd app/backend && pytest
```

The tests start a throw-away `postgres:18` container (Docker required) or use the superuser
connection in `CUE_TEST_ADMIN_URL`. Each test gets its own database, migrated from scratch,
and talks to it through the least-privileged API login. Only synthetic data is used.

## Run locally

```bash
cp app/backend/.env.example app/backend/.env      # set three random passwords
docker compose -f app/backend/compose.dev.yaml --env-file app/backend/.env up --build
```

`compose.dev.yaml` is a development convenience, not the deployment (no HTTPS, no worker).

## Provisional values

These are defaults in `cue_api/config.py`, not decisions:

| Setting | Default | Open decision |
| --- | --- | --- |
| Upload size and side limits | 10 MB, 256 to 4096 px | D-19 (R1) |
| Active jobs per user | no cap (`0`) | D-07 |
| Session lifetime | 7 days | – |
| Plan interpreter | not configured | D-18 |
