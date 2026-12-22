# Demo video script (<5 minutes, 9 scenes = demo.py output)

Rule from judging guides: open with the decision, not the architecture.
Record terminal + Meko datapack side by side once registered.

| Time | Scene | Say |
|---|---|---|
| 0:00 | Hook | "Two assistants, two owners. They share work — never private memory. Watch liu fail to read yx's private rule: None. Isolation by construction." |
| 0:35 | Shared board | "The shared layer is a task board: status, next step, one executor, and an approval gate. Payment-gated work can never auto-run." |
| 1:10 | Conflict | "Both edit the same task offline. Vector clocks detect it; the stricter safety gate wins; the losing version stays in the audit trail." |
| 1:50 | Knowledge + learning | "Retrieval is relevance-scored and reports missing terms. Feedback reweights it — the second search scores higher. One agent's learning becomes every agent's advantage." |
| 2:30 | Conversations + artifacts | "Sessions stored verbatim; outputs versioned with provenance — v1 by yx, v2 by liu." |
| 3:00 | Quota scheduling | "liu is low on quota, so work flows to yx; account-bound tasks stay with their owner. This is how the real deployment survives free tiers." |
| 3:35 | Delta sync + tokens | "liu reads only deltas. Measured: 93.3% fewer context characters than re-briefing every round, same quality." |
| 4:10 | Audit | "Why did the agent do that? One explain() call: who, what, when, hash-chained. Tamper with history and verification fails." |
| 4:40 | Close | "SharedDesk: share conclusions, isolate private memory, gate the consequential, prove everything. Built on Meko, battle-tested by two real assistants." |

Recording checklist: datapack visible in Meko portal, terminal font large,
no secrets on screen, captions on, export <5:00.
