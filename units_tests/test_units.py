import json, shutil, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import units
from units import REGISTRY, Pipeline, check_frozen, resolve_word, stage1
from units import registry as R
from units.registry import PipelineError
from units.hangul import compose, decompose, qwerty_to_hangul, hangul_to_qwerty
from units.core import u002, u003, u004, u010, u013
from units import bench


class TestHangul(unittest.TestCase):
    def test_known_keystrokes(self):
        for q, w in {"dkssud": "안녕", "gksrmf": "한글", "rkskek": "가나다", "dkssudgktpdy": "안녕하세요", "rkqt": "값", "ekfr": "닭"}.items():
            self.assertEqual(qwerty_to_hangul(q), w)
    def test_roundtrip(self):
        for w in ["안녕하세요", "값", "닭", "의사", "읽다", "왜", "조선함", "시골길", "뭐", "무결성", "허용목록", "최약고리"]:
            self.assertEqual(qwerty_to_hangul(hangul_to_qwerty(w)), w)
    def test_decompose_compound(self):
        self.assertEqual(decompose("값"), ["ㄱ", "ㅏ", "ㅂ", "ㅅ"]); self.assertEqual(compose(decompose("왜")), "왜")


class TestRegistry(unittest.TestCase):
    def test_numbers_are_consecutive_and_permanent(self):
        self.assertEqual(sorted(REGISTRY), [f"U-{i:03d}" for i in range(1, 14)])
    def test_frozen(self):
        self.assertEqual(check_frozen(), [])
    def test_drift_is_detected(self):
        d = Path(tempfile.mkdtemp()); p = d / "M.json"; m = json.loads(R.MANIFEST_PATH.read_text(encoding="utf-8"))
        m["U-006"]["sha256"] = "0" * 64; m["_modules"]["lexicon.py"] = "0" * 64; m.pop("U-013"); p.write_text(json.dumps(m))
        old = R.MANIFEST_PATH; R.MANIFEST_PATH = p
        try: bad = check_frozen()
        finally: R.MANIFEST_PATH = old; shutil.rmtree(d, True)
        self.assertIn("U-006 CHANGED", bad); self.assertIn("module lexicon.py CHANGED", bad); self.assertIn("U-013 NEW (not frozen)", bad)
    def test_pipeline_type_check_and_trace(self):
        with self.assertRaises(PipelineError): Pipeline(["U-001", "U-004"])          # text -> tokens expected
        out, trace = Pipeline(["U-001", "U-002", "U-003", "U-004"]).run("음 조선함이  조선함이 검증")
        self.assertEqual(out, [("조선함", "이"), ("검증", "")]); self.assertEqual([t["unit"] for t in trace], ["U-001", "U-002", "U-003", "U-004"])


class TestUnits(unittest.TestCase):
    def test_fillers_removed_but_negation_kept(self):
        self.assertEqual(u002("음 어 안 돼요"), ["안", "돼요"]); self.assertIn("아니", u002("음 아니 그게 아니라"))
    def test_stutter(self): self.assertEqual(u003(["가", "가", "나", "가"]), ["가", "나", "가"])
    def test_particles(self):
        self.assertEqual(u004(["조선함이", "시골길에서", "검증"]), [("조선함", "이"), ("시골길", "에서"), ("검증", "")])
    def test_phonetic_keyboard_edit(self):
        r = resolve_word("조선암"); self.assertEqual((r["id"], r["by"]), ("T-0001", "U-006"))
        r = resolve_word("레이여"); self.assertEqual((r["id"], r["by"]), ("T-0003", "U-007"))
        self.assertEqual(resolve_word("해쉬")["best"], "T-0012")                      # generic/phonetic path
    def test_layout_flip(self):
        self.assertEqual((resolve_word("whtjsgka")["id"], resolve_word("whtjsgka")["status"]), ("T-0001", "EXACT"))
        self.assertEqual(u013(qwerty_to_hangul("ledger"))[0][0], "T-0059")             # bare-jamo case that was a real bug
        self.assertEqual(u013(qwerty_to_hangul("TRACE"))[0][0], "T-0058")              # case lost on Korean layout
    def test_nuance_tags(self):
        self.assertTrue(u010(["안", "돼요?"])["negation"]); self.assertTrue(u010(["이거", "하지", "마"])["negation"])
        t = u010(["좀", "실행", "해줘요"]); self.assertTrue(t["hedge"] and t["polite"])
    def test_unresolvable_is_not_forced(self):
        r = resolve_word("zzzzqqq"); self.assertIsNone(r["id"]); self.assertEqual(r["status"], "UNRESOLVED")
    def test_sentence(self):
        s = stage1("음 그 조선함이 조선함이 어 실행 안 돼요?")
        self.assertEqual((s["tokens_in"], s["tokens_kept"]), (8, 4)); self.assertTrue(s["tags"]["negation"] and s["tags"]["question"])
        self.assertEqual([w["id"] for w in s["words"][:2]], ["T-0001", "T-0036"])


class TestBench(unittest.TestCase):
    def test_deterministic_and_no_label_leak(self):
        a, b = bench.build_queries(), bench.build_queries(); self.assertEqual(a, b)
        self.assertTrue(all(q not in bench.ALL for _, q, _ in a))                       # no query equals a lexicon form
    def test_stored_results_match_preregistered_rule(self):
        r = json.loads((Path(units.__file__).parent / "bench_results.json").read_text(encoding="utf-8"))
        d = bench.decide(r)                                                              # recompute from stored numbers
        for k, v in d.items(): self.assertEqual(r["criteria"][k], v, k)
        self.assertEqual(r["frozen_drift"], [])


class TestPetMirrorLayout(unittest.TestCase):
    def test_wrong_layout_term_is_repaired(self):
        from petmirror import PetMirror, Context, Decision
        ctx = Context(user_terms=["조선함"], recent_text=["조선함 점검"])
        r = PetMirror().run("whtjsgka 실행", ctx); self.assertEqual(r["decision"], Decision.ACT); self.assertEqual(r["interpretation"].text, "조선함 실행")
        r2 = PetMirror().run("whtjsgka 실행", Context(user_terms=["조선함"])); self.assertEqual(r2["decision"], Decision.VERIFY)   # no context -> confirm, not auto


if __name__ == "__main__":
    unittest.main()
