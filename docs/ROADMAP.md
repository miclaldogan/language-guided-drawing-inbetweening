# Ten-week roadmap

The official course calendar with the status of every deliverable is in [PROJE_TAKVIMI.md](PROJE_TAKVIMI.md). Where the two differ, the calendar wins.

This is the plan as written at the start, kept for reference. All weeks are planned relative to the course start date (TODO). Milestones depend on consent, compute, and pilot feasibility. The long-term dataset target is not a ten-week completion promise.

| Phase | Week | Planned work | Reviewable outcome |
| --- | --- | --- | --- |
| Phase 1 — R&D | 1 | System requirements; use cases; architecture; AI pipeline; flow diagrams | Reviewed scope and provisional system/AI design |
| Phase 1 — R&D | 2 | UI mockups; database design; technology stack; dataset capture protocol | Mockups, draft schema, stack rationale, approved pilot protocol |
| Phase 1 — R&D | 3 | Pilot dataset; EDA; held-out test split; first baseline model; initial metrics | Pilot quality report, frozen split manifest, baseline feasibility report |
| Phase 2 — Local Development | 4 | Backend skeleton; database; API endpoints | Local API and persistence with documented contracts |
| Phase 2 — Local Development | 5 | Frontend/backend integration; 2–3 AI experiments | Integrated submission flow and comparable experiment records |
| Phase 2 — Local Development | 6 | Model service integration; validation/error handling; experiment analysis | Inference connection, failure paths, experiment comparison |
| Phase 2 — Local Development | 7 | End-to-end MVP | Start/end drawings + instruction → intermediate frames demonstration |
| Phase 3 — Deployment | 8 | Deployable application; model serving; logging | Reproducible deployment plan and resource-bounded serving |
| Phase 4 — Testing & Documentation | 9 | Stress tests; unit/integration tests; AI edge cases; security checks | Test report and documented limitations |
| Phase 4 — Testing & Documentation | 10 | Final benchmark; documentation; demo video; GitHub v1.0; final presentation | Held-out evaluation, course report, tagged release and presentation |

## Feasibility gates

Before capture, approve consent and permitted usage. After the pilot, review pairing/stylization quality and split feasibility. Before fine-tuning, establish a runnable baseline and compute budget. Select models using validation evidence; reserve the held-out test set for final evaluation. If language conditioning or serving exceeds available resources, reduce scope explicitly and report the limitation rather than inventing results.
