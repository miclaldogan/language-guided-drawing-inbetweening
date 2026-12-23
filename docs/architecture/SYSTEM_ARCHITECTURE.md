# System architecture

```mermaid
flowchart LR
    U[Browser] -- HTTPS --> W[Caddy: site, headers, proxy]
    W --> A[API: FastAPI]
    A --> D[(PostgreSQL 18: accounts, plans, job queue)]
    A --> M[(Media volume: drawings, frames, MP4)]
    K[Worker] -- claims jobs --> D
    K --> M
    K -. when configured .-> G[GPU service: ToonCrafter]
    H[Maintenance] --> D
    H --> M
```

| Part | Responsibility | Code |
| --- | --- | --- |
| Web | HTTPS, security headers, the built studio, proxy to the API | `deploy/Caddyfile`, `app/frontend/` |
| API | Accounts, validation, plans, jobs, results. Never generates anything itself | `app/backend/cue_api/` |
| Worker | Claims a queued job (`FOR UPDATE SKIP LOCKED`), makes 16 frames and the MP4, records model, seed and time | `cue_api/worker.py` |
| GPU service | ToonCrafter behind a token, on any 24 GB machine; optional | `app/gpu/` |
| Maintenance | Closes jobs whose worker died and returns their credits; erases expired data | `cue_api/maintenance.py` |
| Database | Metadata, job state and the queue; one role per service, least privilege | [migrations](database-and-diagrams-v2/database/migrations/) |

## Life of a request

Two pictures are decoded and re-encoded on upload. The sentence becomes a plan, which the user
approves. A submission carries an idempotency key, so a repeated click makes one job. The API answers
at once (202) and the page follows the state: queued, running, done, failed or cancelled. If the GPU
service fails, the worker uses the optical-flow baseline and records that.

## Decisions

- **PostgreSQL as the queue**, no separate broker: a job, its credits and its state change in one transaction.
- **Generation outside the API process**, so slow or crashing models never block the site.
- **The plan is stored but not executed.** No model tried so far follows it on real motion
  ([evaluation](../experiments/FINAL_EVALUATION.md)); the interface says so.

The design-stage diagrams are in [database-and-diagrams-v2](database-and-diagrams-v2/README.md); the
research pipeline is in [AI_PIPELINE.md](AI_PIPELINE.md).
