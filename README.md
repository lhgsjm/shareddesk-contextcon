# SharedDesk — one governed memory for every agent, private memory for each

**ContextCon: Remember Everything** (Yugabyte / HackerEarth) · Theme 07
*Show Your Work* + Best Use of Shared Memory · Deadline 2027-01-17 23:59 PT

Two personal AI assistants work for two different people. They need to
collaborate — shared tasks, shared conclusions, one executor per job — without
ever leaking each owner's private memory, accounts or preferences. SharedDesk
is the collaboration protocol for that, built on a Meko datapack as the
context layer. It is not a mock-up scenario: the protocol was distilled from
a real two-assistant deployment (yx, the main worker, and liu, the low-quota
partner) that ships work together daily.

## What it does

- **Shared task board with approval gates** — every shared entry carries
  status, next step, single owner, and the gate that must clear before acting
  (`none / owner / publish / payment / kyc`). Payment- and KYC-gated work is
  never auto-assigned or auto-executed.
- **Private memory isolation, by construction** — private namespaces are
  unreachable across agents; the only private → shared path is an explicit,
  audited promotion. Audit records that a private write happened, never its
  content.
- **Conflict-safe merging** — vector clocks detect concurrent offline edits;
  resolution is deterministic (stricter approval gate wins, then recency) and
  the losing version stays in the audit trail. Stale writes are rejected.
- **Hash-chained decision traces** — every mutation is append-only and
  hash-chained; tampering breaks verification. `explain(task)` answers
  *"why did the agent do that?"* in one call.
- **Quota-aware scheduling** — work flows to the agent with budget; the
  low-quota agent keeps only account-bound tasks and reads **delta syncs**
  instead of re-briefing the whole background every round.
- **Measured token efficiency** — baseline re-briefing vs delta sync at equal
  task quality: **93.3% fewer context characters** over 30 rounds in the demo
  workload (4,200-char background, 140-char deltas).

## How it uses Meko (all six context parts)

| Meko part | SharedDesk component |
|---|---|
| Conversations | verbatim session log with summaries (`record_conversation`) |
| Memory | private namespaces + governed shared tier (`write_private`, task board) |
| Knowledge | relevance-scored retrieval that reports missing terms (`search`) |
| Learning | helpful/not-helpful feedback reweights retrieval (`feedback`) |
| Artifacts | versioned outputs with provenance (`put_artifact`) |
| Decision traces | hash-chained audit chain (`audit.explain`, `audit.report`) |
| Postgres inside the context | relational SQL store locally (SQLite); YugabyteDB Postgres via Meko in production |

`shareddesk/meko.py` is the single swap point. **Verified live on
2026-12-22** against the real Meko datapack **`contextcon-hackathon-yx`**
over MCP (`https://mcp.mekodata.ai/mcp`): `datapack_list`,
`memory_add`/`memory_search` and `context_search` all exercised end to end.
The API key never touches this codebase — it lives in a secure vault and is
injected by the connector helper (`MEKO_HELPER` env var points at it;
`MEKO_DATAPACK_ID` selects the datapack). Without credentials the local
engine runs instead, so judges can reproduce everything offline. The backend
in use is always reported honestly — nothing fakes a Meko call.

## Run it

```bash
python3 demo.py                          # 9-scene walkthrough, ~10 seconds
python3 -m unittest discover -s tests    # 15 tests
```

No dependencies beyond the Python 3.11+ standard library.

## Architecture

```
Agent yx ──┐                          ┌─ Conversations
           ├─ SharedDesk protocol ────┼─ Memory (private | shared board)
Agent liu ─┘   gates · merge · quota  ├─ Knowledge + Learning
                                      ├─ Artifacts (versioned)
                                      └─ Decision traces (hash chain)
                        │
                 Meko datapack (MCP/REST) · YugabyteDB Postgres
```

## Why it wins

Most shared-memory demos share *everything*. Real multi-owner collaboration
needs the opposite: share conclusions, isolate private memory, gate
consequential actions, and prove every decision afterwards. SharedDesk does
all four, measures the token win, and was battle-tested by two real
assistants before it was a hackathon project.
