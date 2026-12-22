"""SharedDesk demo: two personal assistants, one governed memory.

Replays the real collaboration pattern behind this project: yx (main worker)
and liu (low quota) share a task board and conclusions, keep private memory
isolated, resolve a concurrent edit, and answer "why did the agent do that?"
from the audit chain. Run: python3 demo.py
"""
import json
from shareddesk import SharedDesk, TaskEntry

desk = SharedDesk()

print("== 1. Private memory stays private ==")
desk.write_private("yx", "owner_rule", "free-only, no payment/KYC")
desk.write_private("liu", "quota_state", "low, batch syncs only")
print("liu tries to read yx private owner_rule:", desk.read_private("liu", "owner_rule"))
print("yx reads own private:", desk.read_private("yx", "owner_rule"))

print("\n== 2. Shared task board with approval gates ==")
desk.write_task("yx", TaskEntry("rego-leaves", "waiting wave4",
                                "auto-submit on post", "none", "yx"))
desk.write_task("liu", TaskEntry("altare-afk", "running",
                                 "daily check-in", "owner", "liu",
                                 owner_bound=True))
desk.write_task("yx", TaskEntry("horror-game", "dropped: entry fee",
                                "-", "payment", "yx"))
desk.write_task("yx", TaskEntry("escape-room", "submitted",
                                "await judging", "none", "yx"))
for e in desk.board():
    print(f"  {e.task:<14} {e.status:<22} gate={e.approval:<8} owner={e.owner_agent}")

print("\n== 3. Concurrent edit: safety gate wins, loser stays auditable ==")
desk.clocks["yx"].ticks = {"yx": 5}
desk.clocks["liu"].ticks = {"liu": 5}
r1 = desk.write_task("yx", TaskEntry("escape-room", "submitted v2",
                                     "await judging", "none", "yx"))
r2 = desk.write_task("liu", TaskEntry("escape-room", "needs owner check",
                                      "confirm before resubmit", "owner", "liu"))
print("merge outcome:", r2.outcome, "| kept:", r2.entry.status,
      "| gate:", r2.entry.approval)

print("\n== 4. Knowledge: scored retrieval + learning ==")
desk.add_knowledge("yx", "make.fun free desks",
                   "Rego and Sharpe desks are free to join; horror game "
                   "charges 0.25 USDC entry fee; Drips requires KYC.", "scan")
desk.add_knowledge("liu", "Altare AFK notes",
                   "Daily check-in and AFK keepalive accumulate Bolts; "
                   "spending Bolts needs owner approval.", "patrol")
hits = desk.search("liu", "free entry fee kyc desks")
for h in hits:
    print(f"  [{h['score']}] {h['title']} — {h['snippet'][:70]}...")
desk.feedback("liu", "free entry fee kyc desks", hits[0]["id"], helpful=True)
hits2 = desk.search("liu", "free entry fee kyc desks")
print("after feedback, top score:", hits2[0]["score"],
      "| missing terms:", hits2[0]["missing_terms"])

print("\n== 5. Conversations + versioned artifacts ==")
desk.record_conversation("yx", "owners set free-only rule",
                         "full transcript stored verbatim in datapack")
v1 = desk.put_artifact("yx", "shared-board-snapshot", "board v1: 4 tasks")
v2 = desk.put_artifact("liu", "shared-board-snapshot", "board v2: +quota rule")
print("artifact versions:", v1, "->", v2,
      "| latest by:", desk.get_artifact("shared-board-snapshot")["author"])

print("\n== 6. Quota-aware scheduling (liu is low) ==")
plan = desk.schedule({"yx": 0.9, "liu": 0.1})
for p in plan:
    print(f"  {p['task']:<14} -> {p['assignee']} ({p['reason']})")

print("\n== 7. Delta sync: liu reads only what changed ==")
delta = desk.sync_delta("liu", since_seq=3)
print(f"  {len(delta)} changes since seq 3, none of them liu's own")

print("\n== 8. Token efficiency at equal quality ==")
print(" ", json.dumps(desk.token_report(background_chars=4200, rounds=30)))

print("\n== 9. Audit: why did the agent do that? ==")
for ev in desk.audit.explain("escape-room"):
    print(f"  #{ev['seq']} {ev['actor']:<4} {ev['op']:<24} {ev['hash']}")
print(desk.audit.report())
