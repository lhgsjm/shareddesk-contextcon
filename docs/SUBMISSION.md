# Submission copy draft (HackerEarth)

## Title
SharedDesk — one governed memory for every agent, private memory for each

## Tagline
Two AI assistants, two owners, one shared task board — and private memory
that never leaks. Every decision traceable in one call.

## Theme
07 · Show Your Work (Best Auditability), also entering Best Use of Shared Memory.

## Description
Most multi-agent demos share everything. Real collaboration between agents
that serve *different* people needs the opposite: share conclusions, isolate
private memory, gate consequential actions, and prove every decision later.

SharedDesk is that protocol, built on a Meko datapack and distilled from a
real deployment: two personal assistants (yx, the main worker; liu, running
on a tight quota) that ship work together every day. They sync only the
shared layer — task status, conclusions, division of labor — while accounts,
preferences and private memory stay on each side.

**How it uses Meko — all six context parts**
- *Conversations*: verbatim sessions with summaries in the datapack.
- *Memory*: private namespaces per agent plus a governed shared tier; the
  only private→shared path is an explicit, audited promotion.
- *Knowledge*: relevance-scored retrieval that explains what is missing.
- *Learning*: helpful/not-helpful feedback reweights retrieval for both agents.
- *Artifacts*: versioned outputs with provenance.
- *Decision traces*: a hash-chained, append-only audit log. `explain(task)`
  answers "why did the agent do that?" in one call; tampering breaks the chain.
- *Postgres inside the context*: relational store locally, YugabyteDB
  Postgres through Meko in production.

**The collaboration protocol on top**
- Shared task board where every entry carries status, next step, a single
  executor, and an approval gate (owner / publish / payment / KYC).
  Payment- and KYC-gated work is never auto-executed.
- Vector-clock merging for concurrent offline edits: deterministic
  resolution where the stricter safety gate wins, loser preserved in audit.
- Quota-aware scheduling: work flows to the agent with budget; the low-quota
  agent keeps account-bound tasks and reads delta syncs only.
- Measured token efficiency: 93.3% fewer context characters vs re-briefing
  every round, at equal task quality (30-round workload).

## Live Meko verification (2026-12-22)
Real datapack **`contextcon-hackathon-yx`** on Meko Cloud, reached over MCP
at `https://mcp.mekodata.ai/mcp`. Verified live: `datapack_list` shows the
datapack as owner; `memory_add` + `memory_search` round-trip succeeds;
`context_search` returns results with token-savings reporting. The API key
stays in a secure vault — the repo contains no credentials, and the local
engine reproduces the full demo offline for judges.

## Judging alignment
- **Use of Meko (30%)** — all six context parts implemented and exercised;
  live datapack verified above; shared board + feedback learning improve
  context for both agents.
- **Impact (25%)** — distilled from a real two-assistant deployment solving
  duplicate work, private-memory leakage and re-briefing cost daily.
- **Technical (20%)** — stdlib-only, 15 unit tests, hash-chain tamper
  detection, vector-clock merge, deterministic conflict resolution.
- **Innovation (15%)** — governed sharing: isolation by construction,
  stricter-gate-wins merging, quota-aware scheduling, audited promotion.
- **Presentation (10%)** — 9-scene demo video (<5 min), README, this copy.

## Built with
Python 3.11+ (stdlib only), Meko context engine (MCP), YugabyteDB.

## Links
- Repository: (public repo URL after creation)
- Demo video: `shareddesk-demo.mp4` in repo root (<5 min, captioned)
