# Judging alignment (official criteria, verified 2026-12-22)

Source: https://www.hackerearth.com/lp/challenges/contextcon

| Criterion | Weight | Official ask | SharedDesk evidence | Status |
|---|---|---|---|---|
| Use of Meko | 30% | All context parts: conversations, memory, learning, knowledge, artifacts, decision tracing | All six implemented as first-class components (see README table); demo exercises every one | **Live-verified 2026-12-22**: datapack `contextcon-hackathon-yx`, memory round-trip + context_search over MCP |
| | | Blending Postgres inside the context | Relational SQL store (SQLite locally, same schema shape); production path is YugabyteDB Postgres via Meko | Schema done; served by Meko Cloud datapack in production path |
| | | Sharing context and collaboration to improve it | Two agents share board/knowledge/artifacts; feedback learning improves retrieval for both; delta sync | Done, demo scenes 2/4/7 |
| Impact & usefulness | 25% | Real problem, real users | Distilled from a real two-assistant deployment; approval gates + quota scheduling solve daily pain (duplicate work, leaked private memory, re-briefing cost) | Done; story in submission copy |
| Technical execution | 20% | Working demo, code quality, architecture | Stdlib-only package, 15 unit tests, hash-chain tamper detection, vector-clock merge, deterministic conflict resolution | Done |
| Innovation | 15% | Fresh take on multi-agent memory | Governed sharing: private isolation by construction, gate-wins conflict resolution, quota-aware scheduling, audited promotion private→shared | Done |
| Presentation | 10% | Clear demo video + documentation | 9-scene demo script (<5 min), README, submission copy, this table | Video produced: `shareddesk-demo.mp4` (<5 min, captioned) |

## Submission checklist (official)
- [x] Recorded demo < 5 minutes — `shareddesk-demo.mp4`, script in `docs/DEMO_SCRIPT.md`
- [ ] Public GitHub repository — package zipped (`shareddesk-contextcon.zip`); creation needs owner account action
- [x] Documentation: architecture, Meko usage, token metrics — README + this file
- [x] HackerEarth registration — done 2026-12-22
- [x] Free Meko account + datapack `contextcon-hackathon-yx` — live-verified 2026-12-22, key in secure vault

## Risks & mitigations
- **Meko live** → datapack verified; local fallback kept for judges offline.
- **Competitor already submitted auditability entry (Dec 2)** → differentiate on multi-owner governance + quota scheduling + approval gates, not just traces.
- **People's choice** → publish demo clip + write-up once repo is public.
