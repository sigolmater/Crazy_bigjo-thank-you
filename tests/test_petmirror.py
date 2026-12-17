import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from petmirror import PetMirror, Context, Action, Decision, ThinkingEngine, Method
from petmirror.trace import TraceLog, LearningStore

CTX = Context(user_terms=["조선함", "시골길", "TRACE"], recent_text=["조선함 6전 점검"], task_goal="조선함 보고")


class TestEngine(unittest.TestCase):
    def test_input_immutable_and_separate(self):
        r = PetMirror().run("조선암 실행해", CTX)
        with self.assertRaises(Exception):
            r["input"].raw = "x"
        self.assertEqual(r["input"].raw, "조선암 실행해")
        self.assertNotEqual(r["interpretation"].text, r["input"].raw)

    def test_high_confidence_acts(self):
        r = PetMirror().run("조선암 실행해", CTX, Action("echo", lambda t: t))
        self.assertEqual(r["decision"], Decision.ACT)
        self.assertEqual(r["result"].output, "조선함 실행해")

    def test_particle_preserved(self):
        r = PetMirror().run("조선암이 시작", CTX)
        self.assertIn("조선함이", r["interpretation"].text)

    def test_clean_input_passes_through(self):
        r = PetMirror().run("조선함 실행해", CTX, Action("echo", lambda t: t))
        self.assertEqual(r["decision"], Decision.PASS_THROUGH)
        self.assertEqual(r["result"].output, "조선함 실행해")

    def test_low_confidence_never_guesses(self):
        ran = []
        r = PetMirror().run("삼천분 사생하는가", CTX, Action("x", lambda t: ran.append(t)))
        self.assertIn(r["decision"], (Decision.PASS_THROUGH, Decision.ASK))
        if r["decision"] == Decision.ASK:
            self.assertEqual(ran, [])
            self.assertIsNone(r["interpretation"])

    def test_ambiguous_asks(self):
        ctx = Context(user_terms=["시골길", "시골김"])
        r = PetMirror().run("시골긴 열어", ctx, Action("x", lambda t: t))
        self.assertEqual(r["decision"], Decision.ASK)
        self.assertIsNone(r["result"])

    def test_action_error_recorded(self):
        def boom(t): raise RuntimeError("fail")
        r = PetMirror().run("조선암 실행", CTX, Action("b", boom))
        self.assertFalse(r["result"].ok)
        self.assertIn("fail", r["result"].error)

    def test_trace_written_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.jsonl")
            PetMirror(trace=TraceLog(p)).run("조선암 실행", CTX)
            with open(p, encoding="utf-8") as f:
                line = json.loads(f.readline())
            self.assertEqual(line["input_raw"], "조선암 실행")
            self.assertTrue(line["candidates"])


class TestLearning(unittest.TestCase):
    def test_learning_from_feedback_persists_and_boosts(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "l.json")
            ctx = Context(user_terms=["시골길"])          # no context help
            m = PetMirror(learning=LearningStore(p))
            before = m.run("씨고리 열어", ctx)
            self.assertNotEqual(before["decision"], Decision.ACT)
            for _ in range(3):
                m.feedback("씨고리", "시골길")
            m2 = PetMirror(learning=LearningStore(p))      # reload from disk
            after = m2.run("씨고리 열어", ctx)
            self.assertEqual(after["interpretation"].text, "시골길 열어")
            self.assertEqual(after["interpretation"].kind, "learned")
            self.assertGreater(after["interpretation"].score, before["candidates"][0].score
                               if before["interpretation"] is None else before["interpretation"].score)

    def test_rejection_weakens(self):
        s = LearningStore()
        s.confirm("가", "나"); s.reject("가")
        self.assertEqual(s.strength("가"), 0.0)


class TestThinking(unittest.TestCase):
    A = Method("A", lambda t: dict(accuracy=.8, completeness=.7, errors=.8, efficiency=.6, reusability=.5))
    B = Method("B", lambda t: dict(accuracy=.9, completeness=.9, errors=.9, efficiency=.5, reusability=.8))
    C = Method("C", lambda t: dict(accuracy=.81, completeness=.7, errors=.8, efficiency=.6, reusability=.5))

    def test_b_wins_when_clearly_better(self):
        r = ThinkingEngine().select(self.A, self.B, "t")
        self.assertEqual(r["chosen"], "B"); self.assertEqual(r["B"].status, "SIMULATED")

    def test_tie_keeps_a(self):
        self.assertEqual(ThinkingEngine().select(self.A, self.C, "t")["chosen"], "A")

    def test_bad_simulator_rejected(self):
        bad = Method("X", lambda t: dict(accuracy=2))
        with self.assertRaises(ValueError):
            ThinkingEngine().evaluate(bad, "t")


if __name__ == "__main__":
    unittest.main()
