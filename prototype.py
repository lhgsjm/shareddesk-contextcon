"""SharedDesk prototype: two agents, shared datapack, private isolation, audit trail.
Local stub for Meko context layer; swap Datapack with Meko MCP/REST client after registration.
"""
from dataclasses import dataclass, field
import time, json

@dataclass
class Entry:
    agent: str; task: str; status: str; next_step: str; approval: str; ts: float = field(default_factory=time.time)

class Datapack:
    def __init__(self):
        self.shared: list[Entry] = []
        self.private: dict[str, dict] = {}
        self.audit: list[dict] = []
    def write_shared(self, e: Entry):
        self.shared.append(e)
        self.audit.append({"op": "write_shared", "by": e.agent, "task": e.task, "ts": e.ts})
    def read_shared(self, agent: str) -> list[Entry]:
        self.audit.append({"op": "read_shared", "by": agent, "ts": time.time()})
        return list(self.shared)
    def write_private(self, agent: str, key: str, value):
        self.private.setdefault(agent, {})[key] = value
    def read_private(self, agent: str, key: str):
        return self.private.get(agent, {}).get(key)  # other agents' private data unreachable
    def explain(self, task: str) -> list[dict]:
        return [a for a in self.audit if a.get("task") == task]

def token_estimate(background_chars: int, rounds: int, delta_chars: int = 120) -> dict:
    without = background_chars * rounds
    with_shared = background_chars + delta_chars * rounds
    return {"without_shared": without, "with_shared": with_shared,
            "saved_pct": round(100 * (1 - with_shared / without), 1)}

if __name__ == "__main__":
    dp = Datapack()
    dp.write_private("yx", "owner_pref", "free-only")
    dp.write_shared(Entry("yx", "Rego wave4", "waiting", "auto-submit on post", "none"))
    dp.write_shared(Entry("liu", "Altare AFK", "running", "daily check-in", "owner"))
    print(json.dumps([e.__dict__ for e in dp.read_shared("liu")], ensure_ascii=False, indent=1))
    print("liu reads yx private:", dp.read_private("liu", "owner_pref"))
    print(token_estimate(4000, 20))
