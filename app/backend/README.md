# Cue API

Backend skeleton for the Cue web studio (work package İP2.1): accounts and sessions, keyframe
uploads, generation jobs, results. It records and reports jobs; generation itself belongs to
the GPU worker, which claims queued jobs from the same PostgreSQL table and is `cue_api/worker.py` (ToonCrafter on a GPU machine when one is set, otherwise a CPU flow baseline; neither follows the plan yet).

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
| `PATCH /api/auth/me`, `POST /api/auth/password/change`, `/forgot`, `/reset` | Name; change or reset the password (one-time link, 30 minutes) | FR-01 |
| `GET /api/assets`, `PATCH /api/assets/{id}`, `POST /api/assets/{id}/copy` | My drawings, rename, reuse | FR-03, FR-10 |
| `POST /api/assets` | Upload a start or end drawing (PNG/JPEG, checked by decoding) | FR-03 |
| `GET /api/assets/{id}/content`, `DELETE /api/assets/{id}` | Preview or replace an upload | FR-02, FR-03 |
| `GET /api/plans/vocabulary`, `POST /api/plans/validate` | Motion vocabulary; rule-based plan check with reasons | FR-04, FR-05 |
| `POST /api/plans/preview` | English instruction to plan. 422 with the reason when the sentence is not understood | FR-05 |
| `POST /api/jobs` | Submit a generation (idempotent, `Idempotency-Key` header) | FR-05, FR-06, FR-10 |
| `GET /api/jobs`, `GET /api/jobs/{id}` | Library (newest first, keyset pages) and status | FR-07, FR-09, FR-10 |
| `GET /api/jobs/stats` | Counts for the overview | FR-10 |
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
app/backend/dev/run_local.sh      # PostgreSQL, API, worker and web studio: http://localhost:5173
.venv/bin/python app/backend/dev/seed_demo.py data/processed/painted/c10/drawing   # optional demo account
```

Password-reset mail is written to `app/backend/outbox/` unless an SMTP host is set; the development
server shows it at `/__outbox` (this computer only). With `docker compose` installed, `.env.example`
and `compose.dev.yaml` start the database and API alone (set four random passwords).

`compose.dev.yaml` is a development convenience, not the deployment (no HTTPS).

## The GPU in-betweener

The worker makes the in-between frames with ToonCrafter when `CUE_GPU_URL` and `CUE_GPU_TOKEN`
are set, and records `tooncrafter` as the job's model. The service, `app/gpu/tooncrafter_server.py`,
runs on any machine with a 24 GB GPU (an L4 takes about 100 s a clip at 50 steps):

```bash
python app/gpu/tooncrafter_server.py setup                    # code at a fixed commit, weights
CUE_GPU_TOKEN=<long random value> python app/gpu/tooncrafter_server.py serve 8765
```

Give the worker the same token. If the service is not set, times out (`CUE_GPU_TIMEOUT_S`,
300 s) or answers with an error, that job is made with the flow baseline instead and says so.

## Provisional values

These are defaults in `cue_api/config.py`, not decisions:

| Setting | Default | Open decision |
| --- | --- | --- |
| Upload size; stored sides | 25 MB, 64 megapixels; scaled to 256 to 4096 px | D-19 (R1) |
| Active jobs per user | no cap (`0`) | D-07 |
| Session lifetime | 7 days | – |
| Plan interpreter | not configured | D-18 |
