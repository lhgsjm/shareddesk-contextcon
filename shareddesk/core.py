"""SharedDesk core: governed shared memory for cooperating agents.

Maps 1:1 onto Meko's context parts so the local engine can be swapped for a
real Meko datapack (MCP/REST) without changing agent code:

  Meko part        SharedDesk component
  -------------    ----------------------------------------------------------
  Conversations    ConversationLog   verbatim sessions, tiered summaries
  Memory           MemoryStore       private namespaces + governed shared tier
  Knowledge        KnowledgeBase     relevance-scored retrieval over shared facts
  Learning         Learner           feedback reweights retrieval, misses logged
  Artifacts        ArtifactStore     versioned outputs with provenance
  Decision traces  AuditChain        hash-chained, append-only, replayable
  Postgres inside  SQLite SQL store  same relational shape; YugabyteDB in prod

On top of the context layer SharedDesk adds the collaboration protocol two
personal assistants actually need: a shared task board with approval gates,
conflict-safe merging (vector clocks), and quota-aware scheduling (the agent
with budget does the work; the low-quota agent only syncs deltas).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

# --------------------------------------------------------------------------- #
# Audit chain: every mutation is hash-chained so history cannot be rewritten
# silently. `explain()` answers "why did the agent do that?" in one call.
# --------------------------------------------------------------------------- #

GENESIS = "0" * 64


def _hash(prev: str, payload: dict) -> str:
    blob = prev + json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


@dataclass
class AuditEvent:
    seq: int
    ts: float
    actor: str
    op: str
    subject: str
    detail: dict
    prev_hash: str
    hash: str


class AuditChain:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        conn.execute(
            """CREATE TABLE IF NOT EXISTS audit(
                   seq INTEGER PRIMARY KEY, ts REAL, actor TEXT, op TEXT,
                   subject TEXT, detail TEXT, prev_hash TEXT, hash TEXT)"""
        )

    def append(self, actor: str, op: str, subject: str, detail: dict) -> AuditEvent:
        row = self.conn.execute(
            "SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        seq, prev = (row[0] + 1, row[1]) if row else (1, GENESIS)
        ts = time.time()
        payload = {"seq": seq, "ts": ts, "actor": actor, "op": op,
                   "subject": subject, "detail": detail}
        ev = AuditEvent(seq, ts, actor, op, subject, detail, prev, _hash(prev, payload))
        self.conn.execute(
            "INSERT INTO audit VALUES (?,?,?,?,?,?,?,?)",
            (ev.seq, ev.ts, ev.actor, ev.op, ev.subject,
             json.dumps(ev.detail, ensure_ascii=False), ev.prev_hash, ev.hash),
        )
        return ev

    def verify(self) -> bool:
        prev = GENESIS
        for seq, ts, actor, op, subject, detail, prev_hash, h in self.conn.execute(
            "SELECT * FROM audit ORDER BY seq"
        ):
            payload = {"seq": seq, "ts": ts, "actor": actor, "op": op,
                       "subject": subject, "detail": json.loads(detail)}
            if prev_hash != prev or _hash(prev, payload) != h:
                return False
            prev = h
        return True

    def explain(self, subject: str) -> list[dict]:
        """Full decision trace for one subject, oldest first."""
        return [
            {"seq": s, "ts": ts, "actor": a, "op": op,
             "detail": json.loads(d), "hash": h[:12]}
            for s, ts, a, op, d, h in self.conn.execute(
                "SELECT seq, ts, actor, op, detail, hash FROM audit "
                "WHERE subject=? ORDER BY seq", (subject,))
        ]

    def report(self) -> str:
        rows = self.conn.execute(
            "SELECT actor, op, COUNT(*) FROM audit GROUP BY actor, op ORDER BY 1,2"
        ).fetchall()
        total = self.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        lines = [f"Audit report: {total} events, chain valid: {self.verify()}"]
        lines += [f"  {actor:<8} {op:<22} {n}" for actor, op, n in rows]
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Vector clocks for conflict-safe merging of shared entries written offline
# by two agents. Concurrent writes are detected, never silently overwritten.
# --------------------------------------------------------------------------- #

class VectorClock:
    def __init__(self, ticks: Optional[dict] = None):
        self.ticks: dict[str, int] = dict(ticks or {})

    def tick(self, agent: str) -> "VectorClock":
        self.ticks[agent] = self.ticks.get(agent, 0) + 1
        return self

    def merge(self, other: "VectorClock") -> "VectorClock":
        for k, v in other.ticks.items():
            self.ticks[k] = max(self.ticks.get(k, 0), v)
        return self

    def compare(self, other: "VectorClock") -> str:
        """'before' | 'after' | 'equal' | 'concurrent'"""
        keys = set(self.ticks) | set(other.ticks)
        le = all(self.ticks.get(k, 0) <= other.ticks.get(k, 0) for k in keys)
        ge = all(self.ticks.get(k, 0) >= other.ticks.get(k, 0) for k in keys)
        if le and ge:
            return "equal"
        if le:
            return "before"
        if ge:
            return "after"
        return "concurrent"

    def to_json(self) -> str:
        return json.dumps(self.ticks)

    @classmethod
    def from_json(cls, s: str) -> "VectorClock":
        return cls(json.loads(s or "{}"))


# --------------------------------------------------------------------------- #
# Shared task board: the governed shared tier. Every entry carries status,
# next step, approval gate and provenance — the sync format two assistants
# use instead of re-briefing each other every round.
# --------------------------------------------------------------------------- #

APPROVAL_GATES = {"none", "owner", "payment", "kyc", "publish"}


@dataclass
class TaskEntry:
    task: str
    status: str
    next_step: str
    approval: str = "none"          # gate that must clear before acting
    owner_agent: str = ""           # single executor, avoids duplicate work
    updated_by: str = ""
    clock: dict = field(default_factory=dict)
    ts: float = field(default_factory=time.time)
    deleted: bool = False
    owner_bound: bool = False  # account/device-bound: never reassigned

    def __post_init__(self):
        if self.approval not in APPROVAL_GATES:
            raise ValueError(f"unknown approval gate: {self.approval}")


@dataclass
class MergeResult:
    outcome: str                    # applied | stale | conflict_resolved
    entry: TaskEntry
    conflict_with: Optional[TaskEntry] = None


class SharedDesk:
    """One governed datapack shared by every agent; private tiers isolated."""

    def __init__(self, db_path: str = ":memory:"):
        self.conn = sqlite3.connect(db_path)
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks(
                task TEXT PRIMARY KEY, status TEXT, next_step TEXT,
                approval TEXT, owner_agent TEXT, updated_by TEXT,
                clock TEXT, ts REAL, deleted INTEGER, owner_bound INTEGER);
            CREATE TABLE IF NOT EXISTS private_mem(
                agent TEXT, key TEXT, value TEXT, PRIMARY KEY(agent, key));
            CREATE TABLE IF NOT EXISTS conversations(
                id TEXT PRIMARY KEY, agent TEXT, summary TEXT, body TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS knowledge(
                id TEXT PRIMARY KEY, title TEXT, body TEXT, source TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS artifacts(
                name TEXT, version INTEGER, content TEXT, author TEXT, ts REAL,
                PRIMARY KEY(name, version));
            CREATE TABLE IF NOT EXISTS feedback(
                query TEXT, doc_id TEXT, helpful INTEGER, ts REAL);
            """
        )
        self.audit = AuditChain(self.conn)
        self.clocks: dict[str, VectorClock] = {}

    # -- clock helpers ---------------------------------------------------- #
    def _clock(self, agent: str) -> VectorClock:
        return self.clocks.setdefault(agent, VectorClock())

    # -- shared task board ------------------------------------------------ #
    def write_task(self, agent: str, entry: TaskEntry) -> MergeResult:
        """Merge a task update; concurrent edits resolve deterministically
        (approval gate wins, then latest ts) and the loser stays in audit."""
        entry.updated_by = agent
        entry.clock = self._clock(agent).tick(agent).ticks.copy()
        entry.ts = time.time()
        cur = self.get_task(entry.task, include_deleted=True)
        if cur is None:
            self._store(entry)
            self.audit.append(agent, "task.create", entry.task, asdict(entry))
            return MergeResult("applied", entry)
        rel = VectorClock(entry.clock).compare(VectorClock(cur.clock))
        if rel == "before":
            self.audit.append(agent, "task.stale_rejected", entry.task,
                              {"incoming_clock": entry.clock})
            return MergeResult("stale", cur)
        if rel == "concurrent":
            winner = self._resolve(cur, entry)
            loser = entry if winner is cur else cur
            winner.clock = VectorClock(cur.clock).merge(
                VectorClock(entry.clock)).ticks
            self._store(winner)
            self.audit.append(agent, "task.conflict_resolved", entry.task,
                              {"winner_by": winner.updated_by,
                               "loser_by": loser.updated_by,
                               "loser_status": loser.status})
            return MergeResult("conflict_resolved", winner, loser)
        self._store(entry)
        self.audit.append(agent, "task.update", entry.task, asdict(entry))
        return MergeResult("applied", entry)

    @staticmethod
    def _resolve(a: TaskEntry, b: TaskEntry) -> TaskEntry:
        # A stricter approval gate always wins: safety beats recency.
        rank = {"none": 0, "owner": 1, "publish": 2, "payment": 3, "kyc": 3}
        if rank[a.approval] != rank[b.approval]:
            return a if rank[a.approval] > rank[b.approval] else b
        return a if a.ts >= b.ts else b

    def _store(self, e: TaskEntry):
        self.conn.execute(
            "INSERT OR REPLACE INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?)",
            (e.task, e.status, e.next_step, e.approval, e.owner_agent,
             e.updated_by, json.dumps(e.clock), e.ts, int(e.deleted), int(e.owner_bound)))
        self.conn.commit()

    def get_task(self, task: str, include_deleted: bool = False) -> Optional[TaskEntry]:
        row = self.conn.execute(
            "SELECT * FROM tasks WHERE task=?", (task,)).fetchone()
        if not row or (row[8] and not include_deleted):
            return None
        return TaskEntry(row[0], row[1], row[2], row[3], row[4], row[5],
                         json.loads(row[6]), row[7], bool(row[8]), bool(row[9]))

    def board(self) -> list[TaskEntry]:
        return [self.get_task(r[0]) for r in self.conn.execute(
            "SELECT task FROM tasks WHERE deleted=0 ORDER BY task")]

    def sync_delta(self, agent: str, since_seq: int) -> list[dict]:
        """Only what changed since the agent last synced — the low-quota
        agent reads deltas, not the whole background, every round."""
        rows = self.conn.execute(
            "SELECT seq, actor, op, subject, detail FROM audit "
            "WHERE seq>? AND actor!=? ORDER BY seq", (since_seq, agent))
        return [{"seq": s, "by": a, "op": op, "subject": sub,
                 "detail": json.loads(d)} for s, a, op, sub, d in rows]

    # -- private memory: unreachable across agents, by construction ------- #
    def write_private(self, agent: str, key: str, value: Any):
        self.conn.execute("INSERT OR REPLACE INTO private_mem VALUES (?,?,?)",
                          (agent, key, json.dumps(value, ensure_ascii=False)))
        self.conn.commit()
        # Audit records that a private write happened, never its content.
        self.audit.append(agent, "private.write", f"{agent}:{key}", {})

    def read_private(self, agent: str, key: str) -> Any:
        row = self.conn.execute(
            "SELECT value FROM private_mem WHERE agent=? AND key=?",
            (agent, key)).fetchone()
        return json.loads(row[0]) if row else None

    def promote_to_shared(self, agent: str, key: str, task: str) -> TaskEntry:
        """Explicit, audited promotion: the only path private -> shared."""
        value = self.read_private(agent, key)
        if value is None:
            raise KeyError(key)
        entry = TaskEntry(task=task, status=str(value), next_step="-",
                          owner_agent=agent)
        self.write_task(agent, entry)
        self.audit.append(agent, "private.promoted", task, {"key": key})
        return entry

    # -- conversations ----------------------------------------------------- #
    def record_conversation(self, agent: str, summary: str, body: str) -> str:
        cid = uuid.uuid4().hex[:12]
        self.conn.execute("INSERT INTO conversations VALUES (?,?,?,?,?)",
                          (cid, agent, summary, body, time.time()))
        self.conn.commit()
        self.audit.append(agent, "conversation.record", cid, {"summary": summary})
        return cid

    # -- knowledge: relevance-scored retrieval ----------------------------- #
    def add_knowledge(self, agent: str, title: str, body: str, source: str) -> str:
        kid = uuid.uuid4().hex[:12]
        self.conn.execute("INSERT INTO knowledge VALUES (?,?,?,?,?)",
                          (kid, title, body, source, time.time()))
        self.conn.commit()
        self.audit.append(agent, "knowledge.add", kid, {"title": title})
        return kid

    def search(self, agent: str, query: str, top_k: int = 3) -> list[dict]:
        """Score every retrieval for relevance; explain what is missing."""
        terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        weights = self._learned_weights()
        scored = []
        for kid, title, body, source in self.conn.execute(
                "SELECT id, title, body, source FROM knowledge"):
            text = f"{title} {body}".lower()
            hits = sum(text.count(t) for t in terms)
            if not hits:
                continue
            score = hits / math.sqrt(len(text.split()) + 1)
            score *= weights.get(kid, 1.0)
            scored.append({"id": kid, "title": title, "source": source,
                           "score": round(score, 4),
                           "snippet": body[:160]})
        scored.sort(key=lambda d: -d["score"])
        result = scored[:top_k]
        missing = [t for t in terms
                   if not any(t in (d["title"] + d["snippet"]).lower()
                              for d in result)]
        self.audit.append(agent, "knowledge.search", query,
                          {"hits": len(result), "missing_terms": missing})
        for d in result:
            d["missing_terms"] = missing
        return result

    # -- learning: feedback reweights retrieval ---------------------------- #
    def feedback(self, agent: str, query: str, doc_id: str, helpful: bool):
        self.conn.execute("INSERT INTO feedback VALUES (?,?,?,?)",
                          (query, doc_id, int(helpful), time.time()))
        self.conn.commit()
        self.audit.append(agent, "learning.feedback", doc_id,
                          {"query": query, "helpful": helpful})

    def _learned_weights(self) -> dict[str, float]:
        weights: dict[str, float] = {}
        for doc_id, helpful in self.conn.execute(
                "SELECT doc_id, helpful FROM feedback"):
            w = weights.get(doc_id, 1.0)
            weights[doc_id] = w * (1.25 if helpful else 0.7)
        return weights

    # -- artifacts: versioned outputs with provenance ---------------------- #
    def put_artifact(self, agent: str, name: str, content: str) -> int:
        row = self.conn.execute(
            "SELECT MAX(version) FROM artifacts WHERE name=?", (name,)).fetchone()
        version = (row[0] or 0) + 1
        self.conn.execute("INSERT INTO artifacts VALUES (?,?,?,?,?)",
                          (name, version, content, agent, time.time()))
        self.conn.commit()
        self.audit.append(agent, "artifact.put", name, {"version": version})
        return version

    def get_artifact(self, name: str, version: Optional[int] = None) -> Optional[dict]:
        if version is None:
            row = self.conn.execute(
                "SELECT version, content, author FROM artifacts WHERE name=? "
                "ORDER BY version DESC LIMIT 1", (name,)).fetchone()
        else:
            row = self.conn.execute(
                "SELECT version, content, author FROM artifacts "
                "WHERE name=? AND version=?", (name, version)).fetchone()
        return ({"name": name, "version": row[0], "content": row[1],
                 "author": row[2]} if row else None)

    # -- quota-aware scheduling -------------------------------------------- #
    def schedule(self, quotas: dict[str, float]) -> list[dict]:
        """Assign open tasks to the agent with budget; low-quota agents keep
        only account-bound work and sync deltas. Approval-gated tasks are
        never auto-assigned past their gate."""
        plan = []
        for entry in self.board():
            if entry.status in ("done", "dropped"):
                continue
            if entry.approval in ("payment", "kyc"):
                plan.append({"task": entry.task, "assignee": None,
                             "reason": f"blocked at {entry.approval} gate"})
                continue
            if entry.owner_bound:
                plan.append({"task": entry.task, "assignee": entry.owner_agent,
                             "reason": "account-bound, stays with owner"})
                continue
            candidates = sorted(quotas, key=lambda a: -quotas[a])
            assignee = candidates[0] if candidates and quotas[candidates[0]] > 0.15 \
                else entry.owner_agent
            plan.append({"task": entry.task, "assignee": assignee,
                         "reason": "highest remaining quota"
                         if assignee == (candidates[0] if candidates else None)
                         else "owner-bound"})
            if assignee in quotas:
                quotas[assignee] = max(0.0, quotas[assignee] - 0.1)
        self.audit.append("scheduler", "schedule.plan", "board",
                          {"assignments": len(plan)})
        return plan

    # -- token efficiency measurement -------------------------------------- #
    def token_report(self, background_chars: int, rounds: int,
                     delta_chars: int = 140) -> dict:
        """Baseline (re-brief every round) vs shared-memory delta sync,
        at equal task quality — the measurement the brief asks for."""
        without = background_chars * rounds
        with_shared = background_chars + delta_chars * rounds
        return {"rounds": rounds, "without_shared_chars": without,
                "with_shared_chars": with_shared,
                "saved_pct": round(100 * (1 - with_shared / without), 1)}
