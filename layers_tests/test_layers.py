import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from layers import Workspace, LayerViolation, LayerLocked, seed_project_workspace


def ws():
    w = Workspace(); w.add_layer("A", "src", "REAL"); w.add_layer("B", "work", "VIRTUAL"); w.add_layer("C", "est", "SIM"); return w


class T(unittest.TestCase):
    def test_cannot_write_into_other_layer(self):
        with self.assertRaises(LayerViolation): ws().write("B", "A", "x")
    def test_read_only_lower_layers(self):
        w = ws(); a = w.write("A", "A", "a", "REAL"); b = w.write("B", "B", "b", "VIRTUAL"); c = w.write("C", "C", "c", "SIM")
        self.assertEqual({i.id for i in w.readable("B")}, {a.id}); self.assertEqual({i.id for i in w.readable("A")}, set())
        self.assertEqual({i.id for i in w.readable("C")}, {a.id, b.id})
    def test_reference_must_point_down(self):
        w = ws(); b = w.write("B", "B", "b", "VIRTUAL")
        with self.assertRaises(LayerViolation): w.write("A", "A", "a", "REAL", refs=[b.id])
    def test_ceiling_caps_claim(self):
        it = ws().write("C", "C", "est", "REAL"); self.assertEqual(it.effective, "SIM"); self.assertTrue(it.capped)
    def test_weakest_link_through_chain(self):
        w = ws(); c = w.write("C", "C", "est", "SIM")
        w.add_layer("D", "report", "REAL"); d = w.write("D", "D", "claim", "REAL", refs=[c.id])
        self.assertEqual(d.effective, "SIM"); self.assertTrue(d.capped)
    def test_context_does_not_cap_but_must_point_down(self):
        w = ws(); c = w.write("C", "C", "intent", "SIM")
        w2 = Workspace(); w2.add_layer("I", "intent", "SIM"); w2.add_layer("B", "build", "VIRTUAL")
        i = w2.write("I", "I", "intent", "SIM"); b = w2.write("B", "B", "built", "VIRTUAL", context=[i.id])
        self.assertEqual(b.effective, "VIRTUAL"); self.assertFalse(b.capped)          # intent is lineage, not evidence
        with self.assertRaises(LayerViolation): w2.write("I", "I", "x", "SIM", context=[b.id])
    def test_sound_chain_keeps_grade(self):
        w = ws(); a = w.write("A", "A", "a", "REAL"); b = w.write("B", "B", "b", "VIRTUAL", refs=[a.id])
        self.assertEqual(b.effective, "VIRTUAL"); self.assertFalse(b.capped)
    def test_non_destructive_revision(self):
        w = ws(); b1 = w.write("B", "B", "v1", "VIRTUAL"); b2 = w.write("B", "B", "v2", "VIRTUAL", supersedes=b1.id)
        self.assertEqual(b2.rev, 2); self.assertIn(b1.id, w.layers["B"].items)                    # old kept
        self.assertEqual([r["text"] for r in w.composite() if r["layer"] == "B"], ["v2"])         # only latest shown
        with self.assertRaises(LayerViolation): w.write("C", "C", "x", "SIM", supersedes=b1.id)   # can't revise others
    def test_lock_and_hide(self):
        w = ws(); w.write("A", "A", "a", "REAL"); w.set_flag("A", locked=True)
        with self.assertRaises(LayerLocked): w.write("A", "A", "more", "REAL")
        w.set_flag("A", visible=False); self.assertEqual(w.composite(), []); self.assertEqual(len(w.layers["A"].items), 1)   # hidden != deleted
    def test_composite_order_and_task_bundle(self):
        w = ws(); w.write("B", "B", "b1", "VIRTUAL", "t1"); w.write("A", "A", "a1", "REAL", "t1"); w.write("A", "A", "a2", "REAL", "t2")
        self.assertEqual([r["layer"] for r in w.composite()], ["A", "A", "B"])
        bt = w.composite("task"); self.assertEqual([(r["task"], r["layer"]) for r in bt], [("t1", "A"), ("t1", "B"), ("t2", "A")])
    def test_history_tamper_evident(self):
        w = ws(); w.write("A", "A", "a", "REAL"); self.assertTrue(w.verify_history())
        w.history[1]["data"]["claimed"] = "VIRTUAL"; self.assertFalse(w.verify_history())
    def test_project_seed_overclaim_is_caught(self):
        w = seed_project_workspace(); rows = {r["text"]: r for r in w.composite()}
        price = rows["Developer License 가격은 ₩690,000"]; ok = rows["커널은 패치 후 사용 가능, 테스트 통과"]
        self.assertEqual((price["claimed"], price["effective"], price["capped"]), ("VIRTUAL", "SIM", True))
        self.assertEqual((ok["effective"], ok["capped"]), ("VIRTUAL", False)); self.assertEqual(w.weakest(), "SIM")


if __name__ == "__main__":
    unittest.main()
