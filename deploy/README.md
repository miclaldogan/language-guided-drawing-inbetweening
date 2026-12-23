# Deployment

One command starts everything on a machine with Docker and the Compose plugin:

```bash
deploy/up.sh
```

The first run takes a few minutes (images are built) and creates `deploy/.env` with random
passwords, readable only by you and ignored by Git. When it returns, the studio answers at
<https://localhost:8443>. The certificate is made by Caddy itself for `localhost`, so the browser
warns once; on a real domain Caddy fetches a trusted one.

| Service | What it does |
| --- | --- |
| `db` | PostgreSQL 18: accounts, drawings' metadata, the job queue |
| `migrate` | Applies the migrations, registers the model version, then exits |
| `api` | FastAPI, not reachable from outside except through `web` |
| `worker` | Claims queued jobs and makes the in-betweens |
| `maintenance` | Closes lost jobs, erases expired tokens, trash and deleted accounts |
| `web` | Caddy: HTTPS, security headers, the built studio, proxy to the API |

The application containers run without root, without Linux capabilities and each with its own database role.

## On a server

Set these in `deploy/.env`, open ports 80 and 443, and run `deploy/up.sh` again:

```
CUE_SITE_ADDRESS=cue.example.org
CUE_PUBLIC_URL=https://cue.example.org
CUE_HTTP_PORT=80
CUE_HTTPS_PORT=443
```

Real mail, Google and GitHub sign-in and SMS are optional; see
[`docs/SETUP_CREDENTIALS.md`](../docs/SETUP_CREDENTIALS.md). Without a mail server, messages (the
confirmation and password links) are kept in the `outbox` volume:

```bash
docker compose --env-file deploy/.env exec api sh -c 'ls -t /var/lib/cue/outbox | head'
```

## With a GPU

Without a GPU the worker uses the optical-flow baseline ("Quick preview"). To use ToonCrafter, run
`app/gpu/tooncrafter_server.py` on a machine with 24 GB of GPU memory
([instructions](../app/backend/README.md#the-gpu-in-betweener)) and set `CUE_GPU_URL` and
`CUE_GPU_TOKEN`. If that machine does not answer, a job falls back to the baseline and records it.

## Everyday commands

```bash
alias cue='docker compose --env-file deploy/.env'
cue ps                      # state of the services
cue logs -f api worker      # logs: request line, status and time, never query strings or bodies
cue down                    # stop; the data stays in the volumes
cue down --volumes          # stop and erase every account, drawing and animation
```

Back up the database and the media volume together, and keep `CUE_SECRET_KEY`: two-step secrets
cannot be read without it.

```bash
cue exec -T db pg_dump -U postgres -Fc cue > cue.dump
docker run --rm -v cue_media:/m -v "$PWD":/out alpine tar czf /out/media.tgz -C /m .
```

## Checks against a running system

They create made-up accounts, so do not run them on a system people are using.

| Command | Checks |
| --- | --- |
| `cd app/backend && python -m checks.surprise https://localhost:8443 --insecure` | 36 odd pictures and sentences |
| `cd app/backend && python -m checks.stress https://localhost:8443 --insecure` | 40 people at once, 80 jobs |
| `deploy/crash_drill.sh` | Worker killed in a job, database restarted |
| `cd app/frontend && node e2e/audit.mjs https://localhost:8443` | Whole flow, then WCAG and layout on 24 pages |
| `cd app/frontend && node e2e/draw.mjs https://localhost:8443` | Every drawing tool |

Limits per address (sign-ups, wrong passwords) are part of the product. A second run in a row can
meet them; clear them with
`cue exec db psql -U postgres -d cue -c 'DELETE FROM rate_limit'`.

If the build stops with "Temporary failure in name resolution", set `CUE_BUILD_NETWORK=host` in
`deploy/.env` and start again.
