import json, os, sys, tempfile, shutil, unittest, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kernel import core
from petmirror import PetMirror, Context, Decision
from petmirror.kernel_bridge import KernelBridge
from cvm_backend import merkle


def pol(ws, acts): return json.dumps({"version": 1, "workspace": str(ws), "allowed_actions": acts, "fail_closed": True})


class Base(unittest.TestCase):
    def setUp(self):
        self.ws = Path(tempfile.mkdtemp(prefix="kw_")).resolve(); self.out = Path(tempfile.mkdtemp(prefix="ko_")).resolve()
        (self.ws / "a.txt").write_text("hello"); (self.out / "secret").write_text("s")
    def tearDown(self): shutil.rmtree(self.ws, True); shutil.rmtree(self.out, True)


class TestCore(Base):
    def test_hash_and_confinement(self):
        self.assertEqual(core.hash_file(str(self.ws), "a.txt")["sha256"], hashlib.sha256(b"hello").hexdigest())
        os.symlink(self.out / "secret", self.ws / "ln")
        for bad in ("../x", str(self.out / "secret"), "ln", "missing"):
            with self.assertRaises(Exception): core.hash_file(str(self.ws), bad)
        for bad in ("/", str(Path.home())):
            with self.assertRaises(ValueError): core.resolve_workspace(bad)
    def test_action_allowlist(self):
        with self.assertRaises(ValueError): core.run_action(str(self.ws), "shell")
    def test_chain_and_tamper(self):
        for a in ("runtime_facts", "workspace_status"): core.run_action(str(self.ws), a)
        self.assertEqual(core.verify_audit(self.ws)["records"], 2)
        log = self.ws / ".sigol" / "audit.jsonl"; recs = [json.loads(l) for l in log.read_text().splitlines()]
        recs[0]["status"] = "FAIL"; log.write_text("\n".join(json.dumps(r, sort_keys=True) for r in recs) + "\n")
        r = core.verify_audit(self.ws); self.assertFalse(r["valid"]); self.assertEqual(r["reason"], "HASH_MISMATCH")
    def test_corrupt_line_structured_fail(self):
        core.run_action(str(self.ws), "runtime_facts")
        with (self.ws / ".sigol" / "audit.jsonl").open("a") as f: f.write("garbage{\n")
        r = core.verify_audit(self.ws); self.assertFalse(r["valid"]); self.assertEqual(r["reason"], "CORRUPT_RECORD")
    def test_corrupt_log_verify_reports_fail_and_other_actions_refuse(self):
        core.run_action(str(self.ws), "runtime_facts")
        with (self.ws / ".sigol" / "audit.jsonl").open("a") as f: f.write("garbage{\n")
        out = core.run_action(str(self.ws), "verify_audit")
        self.assertFalse(out["result"]["valid"]); self.assertFalse(out["audit"]["appended"])
        with self.assertRaises(ValueError): core.run_action(str(self.ws), "runtime_facts")
    def test_sigol_symlink_cannot_redirect_audit(self):          # original kernel FAILED this
        os.symlink(self.out, self.ws / ".sigol")
        with self.assertRaises(ValueError): core.run_action(str(self.ws), "runtime_facts")
        self.assertFalse((self.out / "audit.jsonl").exists())
    def test_audit_file_symlink_refused(self):
        (self.ws / ".sigol").mkdir(); os.symlink(self.out / "secret", self.ws / ".sigol" / "audit.jsonl")
        with self.assertRaises(ValueError): core.run_action(str(self.ws), "runtime_facts")
    def test_policy_enforced_and_denial_audited(self):          # original did NOT enforce
        p = pol(self.ws, ["runtime_facts"])
        core.run_action(str(self.ws), "runtime_facts", p)
        with self.assertRaises(PermissionError): core.run_action(str(self.ws), "workspace_status", p)
        log = [json.loads(l) for l in (self.ws / ".sigol" / "audit.jsonl").read_text().splitlines()]
        self.assertEqual(log[-1]["status"], "DENIED")
        with self.assertRaises(PermissionError): core.run_action(str(self.ws), "runtime_facts", pol(self.out, ["runtime_facts"]))
        with self.assertRaises(PermissionError): core.run_action(str(self.ws), "runtime_facts", "{bad")
    def test_truncation_detected_only_with_anchor(self):
        for a in ("runtime_facts", "workspace_status", "runtime_facts"): out = core.run_action(str(self.ws), a)
        anchor = {"records": out["audit"]["records"], "head_hash": out["audit"]["record_hash"]}
        log = self.ws / ".sigol" / "audit.jsonl"; lines = log.read_text().splitlines(); log.write_text("\n".join(lines[:-1]) + "\n")
        self.assertTrue(core.verify_audit(self.ws)["valid"])                       # original limitation, still true w/o anchor
        r = core.verify_audit(self.ws, anchor); self.assertFalse(r["valid"]); self.assertIn("ANCHOR", r["reason"])
    def test_concurrent_appends_keep_chain(self):
        import threading
        ts = [threading.Thread(target=core.run_action, args=(str(self.ws), "runtime_facts")) for _ in range(12)]
        [t.start() for t in ts]; [t.join() for t in ts]
        r = core.verify_audit(self.ws); self.assertTrue(r["valid"]); self.assertEqual(r["records"], 12)


class TestBridge(Base):
    CTX = lambda self: Context(user_terms=["runtime_facts", "workspace_status", "verify_audit"], recent_text=["workspace_status 점검"])
    def test_garbled_voice_command_repaired_then_executed_and_anchored(self):
        led = merkle.Ledger(); kb = KernelBridge(str(self.ws), led, pol(self.ws, ["runtime_facts", "workspace_status"]))
        r = PetMirror().run("workspace_statuz", self.CTX(), kb.action())
        self.assertEqual(r["decision"], Decision.ACT); self.assertTrue(r["result"].ok, r["result"].error)
        self.assertEqual(r["result"].output["action"], "workspace_status")
        self.assertEqual(led.size(), 1)
        proof = merkle.inclusion_proof(0, led.leaves)
        self.assertTrue(merkle.verify_inclusion(led.leaves[0], 0, 1, proof, led.root()))
        self.assertTrue(kb.verify()["valid"])
    def test_unclear_command_never_reaches_kernel(self):
        led = merkle.Ledger(); kb = KernelBridge(str(self.ws), led)
        r = PetMirror().run("삼천분 사생하는가", self.CTX(), kb.action())
        self.assertNotEqual(r["decision"], Decision.ACT)
        self.assertFalse((self.ws / ".sigol").exists()); self.assertEqual(led.size(), 0)
    def test_policy_denial_surfaces_as_failed_result_not_execution(self):
        led = merkle.Ledger(); kb = KernelBridge(str(self.ws), led, pol(self.ws, ["runtime_facts"]))
        r = PetMirror().run("workspace_status", self.CTX(), kb.action())
        self.assertFalse(r["result"].ok); self.assertIn("not permitted", r["result"].error); self.assertEqual(led.size(), 0)
    def test_bridge_catches_truncation_via_ledger_anchor(self):
        led = merkle.Ledger(); kb = KernelBridge(str(self.ws), led)
        for t in ("runtime_facts", "workspace_status"): PetMirror().run(t, self.CTX(), kb.action())
        log = self.ws / ".sigol" / "audit.jsonl"; lines = log.read_text().splitlines(); log.write_text(lines[0] + "\n")
        v = kb.verify(); self.assertFalse(v["valid"])


if __name__ == "__main__":
    unittest.main()
