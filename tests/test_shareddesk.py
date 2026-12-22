import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shareddesk import SharedDesk, TaskEntry, VectorClock


class TestIsolation(unittest.TestCase):
    def setUp(self): self.d = SharedDesk()
    def test_private_unreachable_across_agents(self):
        self.d.write_private("yx", "secret", 1)
        self.assertIsNone(self.d.read_private("liu", "secret"))
        self.assertEqual(self.d.read_private("yx", "secret"), 1)
    def test_private_content_never_in_audit(self):
        self.d.write_private("yx", "k", "sensitive-value")
        blob = str(self.d.audit.explain("yx:k"))
        self.assertNotIn("sensitive-value", blob)
    def test_promotion_is_explicit_and_audited(self):
        self.d.write_private("yx", "rule", "free-only")
        self.d.promote_to_shared("yx", "rule", "owner-rule")
        ops = [e["op"] for e in self.d.audit.explain("owner-rule")]
        self.assertIn("private.promoted", ops)


class TestBoardAndMerge(unittest.TestCase):
    def setUp(self): self.d = SharedDesk()
    def test_board_and_gates(self):
        self.d.write_task("yx", TaskEntry("t", "open", "do", "payment", "yx"))
        self.assertEqual(self.d.board()[0].approval, "payment")
        with self.assertRaises(ValueError):
            TaskEntry("x", "s", "n", "bogus-gate")
    def test_concurrent_conflict_gate_wins(self):
        self.d.write_task("yx", TaskEntry("t", "v1", "-", "none", "yx"))
        self.d._clock("yx").ticks = {"yx": 9}
        self.d._clock("liu").ticks = {"liu": 9}
        self.d.write_task("yx", TaskEntry("t", "fast", "-", "none", "yx"))
        r = self.d.write_task("liu", TaskEntry("t", "careful", "-", "owner", "liu"))
        self.assertEqual(r.outcome, "conflict_resolved")
        self.assertEqual(self.d.get_task("t").approval, "owner")
    def test_stale_write_rejected(self):
        self.d._clock("yx").ticks = {"yx": 5}
        self.d.write_task("yx", TaskEntry("t", "new", "-", "none", "yx"))
        self.d._clock("yx").ticks = {"yx": 1}
        r = self.d.write_task("yx", TaskEntry("t", "old", "-", "none", "yx"))
        self.assertEqual(r.outcome, "stale")
        self.assertEqual(self.d.get_task("t").status, "new")
    def test_delta_sync_excludes_own_changes(self):
        self.d.write_task("yx", TaskEntry("a", "open", "-", "none", "yx"))
        self.d.write_task("liu", TaskEntry("b", "open", "-", "none", "liu"))
        delta = self.d.sync_delta("liu", since_seq=0)
        self.assertTrue(all(d["by"] != "liu" for d in delta))


class TestAudit(unittest.TestCase):
    def test_chain_verifies_and_detects_tamper(self):
        d = SharedDesk()
        for i in range(12):  # brief wants >=10 decision traces
            d.write_task("yx", TaskEntry(f"t{i}", "open", "-", "none", "yx"))
        self.assertTrue(d.audit.verify())
        d.conn.execute("UPDATE audit SET actor='mallory' WHERE seq=3")
        self.assertFalse(d.audit.verify())
    def test_explain_answers_why(self):
        d = SharedDesk()
        d.write_task("yx", TaskEntry("t", "open", "-", "none", "yx"))
        d.write_task("yx", TaskEntry("t", "done", "-", "none", "yx"))
        trace = d.audit.explain("t")
        self.assertEqual([e["op"] for e in trace],
                         ["task.create", "task.update"])


class TestKnowledgeLearningArtifacts(unittest.TestCase):
    def setUp(self):
        self.d = SharedDesk()
        self.k1 = self.d.add_knowledge("yx", "free desks",
                                       "rego sharpe free entry", "scan")
        self.d.add_knowledge("liu", "afk notes", "daily checkin bolts", "patrol")
    def test_search_scores_and_reports_missing(self):
        hits = self.d.search("liu", "free entry nonexistentterm")
        self.assertEqual(hits[0]["id"], self.k1)
        self.assertIn("nonexistentterm", hits[0]["missing_terms"])
    def test_feedback_reweights(self):
        before = self.d.search("liu", "free entry")[0]["score"]
        self.d.feedback("liu", "free entry", self.k1, helpful=True)
        after = self.d.search("liu", "free entry")[0]["score"]
        self.assertGreater(after, before)
    def test_artifact_versions(self):
        self.assertEqual(self.d.put_artifact("yx", "snap", "v1"), 1)
        self.assertEqual(self.d.put_artifact("liu", "snap", "v2"), 2)
        self.assertEqual(self.d.get_artifact("snap", 1)["content"], "v1")
        self.assertEqual(self.d.get_artifact("snap")["author"], "liu")


class TestSchedulingAndTokens(unittest.TestCase):
    def test_quota_and_gate_blocking(self):
        d = SharedDesk()
        d.write_task("yx", TaskEntry("free-task", "open", "-", "none", "liu"))
        d.write_task("yx", TaskEntry("paid-task", "open", "-", "payment", "yx"))
        plan = {p["task"]: p for p in d.schedule({"yx": 0.9, "liu": 0.05})}
        self.assertEqual(plan["free-task"]["assignee"], "yx")
        self.assertIsNone(plan["paid-task"]["assignee"])
    def test_token_savings(self):
        r = SharedDesk().token_report(4200, 30)
        self.assertGreater(r["saved_pct"], 80)


class TestVectorClock(unittest.TestCase):
    def test_compare(self):
        a, b = VectorClock({"x": 1}), VectorClock({"y": 1})
        self.assertEqual(a.compare(b), "concurrent")
        self.assertEqual(a.compare(VectorClock({"x": 1})), "equal")
        self.assertEqual(a.compare(VectorClock({"x": 2})), "before")


if __name__ == "__main__":
    unittest.main()
