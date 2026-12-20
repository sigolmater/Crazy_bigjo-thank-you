"""M11/M12/M17/M19: run tests, build REQ->TEST traceability from REAL results, mutation check, write reports + hashes."""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest, io
from .requirements import REQS
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def run_tests(cwd=ROOT):
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "sigol_sim_tests", "-v"], cwd=cwd, capture_output=True, text=True, env={**os.environ, "PYTHONWARNINGS": "ignore"})
    res = {}
    for m in re.finditer(r"^test_(T_[A-Z]+_\d+)[a-z]?\w*\s+\(.*?\)(?:\n.*?)? \.\.\. (ok|FAIL|ERROR|skipped.*)$", r.stderr, re.M):
        k = m.group(1).replace("_", "-"); v = "PASS" if m.group(2) == "ok" else m.group(2)
        res[k] = v if res.get(k, "PASS") == "PASS" else res[k]      # several methods per ID: all must pass
    return res, r.returncode, r.stderr

def trace(res):
    rows = []
    for rid, cat, text, src, tids in REQS:
        st = [res.get(t.replace("_", "-"), "NOT_EXECUTED") for t in tids]
        rows.append({"req": rid, "category": cat, "text": text, "source": src, "tests": dict(zip(tids, st)),
                     "status": "PASS" if all(x == "PASS" for x in st) else "FAIL_OR_NOT_EXECUTED"})
    return rows

MUTANTS = [  # (file, old, new, description) -- each must make the suite FAIL, else the tests are too weak
 ("sigol_sim/signing.py", "hmac.compare_digest(got, exp)", "True", "skip shopify/github signature check"),
 ("sigol_sim/signing.py", "if abs((now if now is not None else time.time()) - ts) > STRIPE_TOLERANCE:", "if False:", "drop replay window"),
 ("sigol_sim/processor.py", "if row:\n            c.execute(\"ROLLBACK\")", "if False:\n            c.execute(\"ROLLBACK\")", "drop delivery dedupe"),
 ("sigol_sim/processor.py", "if c.execute(\"SELECT 1 FROM events WHERE source_event_id=? AND status='done'\", (src,)).fetchone():", "if False:", "drop source-event dedupe"),
 ("sigol_sim/processor.py", "c.execute(\"BEGIN IMMEDIATE\")", "c.execute(\"BEGIN\") if False else None", "no transaction"),
 ("sigol_sim/business.py", "if version != o[\"ver\"]: raise RuleViolation(\"STALE_QUOTE\")", "pass", "accept stale approval"),
 ("sigol_sim/business.py", "if o[\"refunded\"] + amount > o[\"paid\"]: raise RuleViolation(\"REFUND_OVER_PAID\")", "pass", "no refund limit"),
 ("sigol_sim/business.py", "if o[\"state\"] not in (\"INVOICE\", \"PAYMENT\"): raise RuleViolation(\"PAYMENT_BEFORE_INVOICE\")", "pass", "accept payment before invoice"),
 ("sigol_sim/permissions.py", "if approval and approval.get(\"action\") == action and approval.get(\"by\") == \"USER\":", "if True:", "approval bypass"),
]
def mutation_check():
    out = []
    for f, old, new, desc in MUTANTS:
        d = tempfile.mkdtemp(); dst = os.path.join(d, "w")
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules", "*.db"))
        p = os.path.join(dst, f); s = open(p).read()
        if old not in s: out.append({"mutant": desc, "result": "MUTATION_NOT_APPLIED"}); continue
        open(p, "w").write(s.replace(old, new, 1))
        _, rc, _ = run_tests(dst)
        out.append({"mutant": desc, "result": "KILLED" if rc != 0 else "SURVIVED"}); shutil.rmtree(d, ignore_errors=True)
    return out

def main():
    res, rc, err = run_tests()
    rows = trace(res); muts = mutation_check()
    rep = {"version": "1.0.0", "suite_rc": rc, "tests": res, "traceability": rows, "mutation": muts,
           "evidence_level_cap": "E1 (self tests; vendor docs NOT fetched; no independent validator)"}
    os.makedirs(os.path.join(ROOT, "sigol_sim", "out"), exist_ok=True)
    json.dump(rep, open(os.path.join(ROOT, "sigol_sim", "out", "report.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"rc": rc, "tests": len(res), "pass": sum(v == "PASS" for v in res.values()),
          "req_pass": sum(r["status"] == "PASS" for r in rows), "req_total": len(rows),
          "mutants_killed": sum(m["result"] == "KILLED" for m in muts), "mutants": len(muts),
          "survivors": [m for m in muts if m["result"] != "KILLED"]}, ensure_ascii=False))
if __name__ == "__main__": main()
