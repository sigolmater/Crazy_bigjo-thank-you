import json, os, shutil, sqlite3, subprocess, sys, tempfile, threading, time, unittest, urllib.request, urllib.error
from sigol_sim import business as B, processor as P, signing as S, permissions as PM
from sigol_sim.server import make_server
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRET = "synthetic-test-secret"          # synthetic, not a real key

def db():
    d = tempfile.mkdtemp(); p = os.path.join(d, "t.db"); return p, P.connect(p)
def ev(i, typ="payment.received", order="O1", amount=100): return json.dumps({"event_id": i, "type": typ, "order_id": order, "amount": amount}).encode()
def seed(c, quote=100, to_state="INVOICE", oid="O1", scen="S-1"):
    c.execute("BEGIN"); cid, _ = B.create_lead(c, f"{oid}@example.invalid", scen); B.create_order(c, oid, cid, scen, cost=40)
    B.set_quote(c, oid, quote); B.approve(c, oid, 1)
    for s in B.STATES[1:B.STATES.index(to_state)+1]:
        if s == "PAYMENT": break
        B.advance(c, oid, s)
    c.execute("COMMIT")
def row(c, oid="O1"): return c.execute("SELECT state,paid,refunded,held_overpay FROM orders WHERE id=?", (oid,)).fetchone()
def post(url, body, headers):
    r = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(r, timeout=10) as x: return x.status, json.loads(x.read())["result"]
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())["result"]

class Sig(unittest.TestCase):
    body = b'{"a": 1,  "b":"\xed\x95\x9c"}'            # odd whitespace + non-ascii: raw bytes matter
    def test_T_SIG_01_each_provider_roundtrip(self):
        for p in ("shopify", "github", "stripe"):
            self.assertTrue(S.verify(p, SECRET, self.body, S.sign(p, SECRET, self.body)), p)
    def test_T_SIG_02_cross_provider_and_reserialised_body_rejected(self):
        h = S.sign("shopify", SECRET, self.body)
        self.assertFalse(S.verify("github", SECRET, self.body, h))
        self.assertFalse(S.verify("shopify", SECRET, json.dumps(json.loads(self.body)).encode(), h))   # re-serialised JSON != raw
        self.assertFalse(S.verify("shopify", "other", self.body, h))
    def test_T_SIG_03_malformed_fails_closed(self):
        for p, h in (("shopify", {}), ("github", {"X-Hub-Signature-256": "garbage"}), ("stripe", {"Stripe-Signature": "t=x"}), ("nope", {})):
            self.assertFalse(S.verify(p, SECRET, self.body, h))
    def test_T_SIG_04_stripe_replay_window(self):
        now = 1_000_000; h = S.sign("stripe", SECRET, self.body, now=now)
        self.assertTrue(S.verify("stripe", SECRET, self.body, h, now=now + 299))
        self.assertFalse(S.verify("stripe", SECRET, self.body, h, now=now + 301))

class Idem(unittest.TestCase):
    def test_T_IDEM_01_same_delivery(self):
        p, c = db(); seed(c)
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60)), (200, "applied"))
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60)), (200, "duplicate_delivery"))
        self.assertEqual(row(c)[1], 60)
    def test_T_IDEM_02_same_event_new_delivery(self):
        p, c = db(); seed(c)
        P.process(c, "D1", ev("E1", amount=60)); self.assertEqual(P.process(c, "D2", ev("E1", amount=60)), (200, "duplicate_event"))
        self.assertEqual(row(c)[1], 60)
    def test_T_IDEM_03_payload_conflict(self):
        p, c = db(); seed(c)
        P.process(c, "D1", ev("E1", amount=60)); self.assertEqual(P.process(c, "D1", ev("E1", amount=99)), (409, "payload_conflict"))
        self.assertEqual(row(c)[1], 60)

class Atom(unittest.TestCase):
    def test_T_ATOM_01_crash_after_write_rolls_back(self):
        p, c = db(); seed(c)
        with self.assertRaises(P.Crash): P.process(c, "D1", ev("E1", amount=60), faults={"after_payment_write": "raise"})
        self.assertEqual(row(c)[1], 0); self.assertEqual(c.execute("SELECT COUNT(*) FROM events").fetchone()[0], 0)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 0)
    def test_T_ATOM_02_retry_after_crash_exactly_once(self):
        p, c = db(); seed(c)
        for pt in ("after_payment_write", "before_event_row", "before_commit"):
            with self.assertRaises(P.Crash): P.process(c, "D1", ev("E1", amount=60), faults={pt: "raise"})
            self.assertEqual(row(c)[1], 0, pt)
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60)), (200, "applied")); self.assertEqual(row(c)[1], 60)
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60))[1], "duplicate_delivery")
class Kill(unittest.TestCase):
    def test_T_KILL_01_real_process_kill(self):
        p, c = db(); seed(c); c.close()
        code = ("import sys;from sigol_sim import processor as P;c=P.connect(sys.argv[1]);"
                "P.process(c,'D1',open(sys.argv[2],'rb').read(),faults={'before_commit':'exit'})")
        bf = p + ".body"
        with open(bf, "wb") as f: f.write(ev("E1", amount=60))
        r = subprocess.run([sys.executable, "-c", code, p, bf], cwd=ROOT, capture_output=True)
        self.assertEqual(r.returncode, 137)
        c = P.connect(p); self.assertEqual(row(c)[1], 0)
        self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60)), (200, "applied")); self.assertEqual(row(c)[1], 60)
class Lock(unittest.TestCase):
    def test_T_LOCK_01(self):
        p, c = db(); seed(c); other = sqlite3.connect(p, isolation_level=None); other.execute("BEGIN IMMEDIATE")
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60)), (503, "db_locked_retry")); other.execute("ROLLBACK")
        self.assertEqual(P.process(c, "D1", ev("E1", amount=60)), (200, "applied")); self.assertEqual(row(c)[1], 60)
class Order(unittest.TestCase):
    def test_T_ORD_01_payment_before_invoice_deferred(self):
        p, c = db(); seed(c, to_state="ORDER")
        self.assertEqual(P.process(c, "D1", ev("E1"))[:1], (422,)); self.assertEqual(row(c)[1], 0)
    def test_T_DLQ_01_bounded_then_dead_letter(self):
        p, c = db(); seed(c, to_state="ORDER"); res = [P.process(c, f"D{i}", ev("E1")) for i in range(P.MAX_ATTEMPTS)]
        self.assertEqual([r[0] for r in res], [422, 422, 200]); self.assertTrue(res[-1][1].startswith("dead_lettered"))
        self.assertEqual(c.execute("SELECT COUNT(*) FROM dlq").fetchone()[0], 1); self.assertEqual(row(c)[1], 0)
    def test_T_RETRY_01(self):
        s = P.backoff_schedule(20); self.assertEqual(max(s), 30.0); self.assertEqual(len(s), 20); self.assertEqual(s[:3], [1.0, 2.0, 4.0])
    def test_T_OUTBOX_01(self):
        p, c = db(); seed(c); P.process(c, "D1", ev("E1", amount=60))
        with self.assertRaises(P.Crash): P.process(c, "D2", ev("E2", amount=10), faults={"before_commit": "raise"})
        P.process(c, "D1", ev("E1", amount=60))
        self.assertEqual(c.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], c.execute("SELECT COUNT(*) FROM events WHERE status='done'").fetchone()[0])

class Biz(unittest.TestCase):
    def setUp(self): self.p, self.c = db(); self.c.execute("BEGIN")
    def lead(self, q=True):
        cid, _ = B.create_lead(self.c, "a@example.invalid", "S", qualified=q); B.create_order(self.c, "O1", cid, "S"); return cid
    def test_T_BIZ_01_stale_quote_approval(self):
        self.lead(); B.set_quote(self.c, "O1", 100); B.set_quote(self.c, "O1", 120)
        with self.assertRaises(B.RuleViolation) as e: B.approve(self.c, "O1", 1)
        self.assertEqual(e.exception.code, "STALE_QUOTE")
    def test_T_BIZ_02_no_approval_no_order(self):
        self.lead(); B.set_quote(self.c, "O1", 100)
        for s in ("QUALIFICATION", "CONSULTATION", "QUOTE", "APPROVAL"): B.advance(self.c, "O1", s)
        with self.assertRaises(B.RuleViolation) as e: B.advance(self.c, "O1", "CONTRACT")
        self.assertEqual(e.exception.code, "NO_VALID_APPROVAL")
    def test_T_BIZ_03_quote_change_after_approval_invalidates(self):
        self.lead(); B.set_quote(self.c, "O1", 100); B.approve(self.c, "O1", 1)
        for s in ("QUALIFICATION", "CONSULTATION", "QUOTE", "APPROVAL", "CONTRACT"): B.advance(self.c, "O1", s)
        B.set_quote(self.c, "O1", 500)
        with self.assertRaises(B.RuleViolation): B.advance(self.c, "O1", "ORDER")
    def test_T_BIZ_04_contract_over_approved(self):
        self.lead(); B.set_quote(self.c, "O1", 100); B.approve(self.c, "O1", 1)
        for s in ("QUALIFICATION", "CONSULTATION", "QUOTE", "APPROVAL"): B.advance(self.c, "O1", s)
        with self.assertRaises(B.RuleViolation) as e: B.advance(self.c, "O1", "CONTRACT", amount=101)
        self.assertEqual(e.exception.code, "CONTRACT_OVER_APPROVED")
    def test_T_BIZ_05_unqualified_and_illegal_jump(self):
        with self.assertRaises(B.RuleViolation): self.lead(q=False)
    def test_T_BIZ_05b_illegal_jump(self):
        self.lead()
        with self.assertRaises(B.RuleViolation) as e: B.advance(self.c, "O1", "DELIVERY")
        self.assertEqual(e.exception.code, "ILLEGAL_TRANSITION")
    def test_T_BIZ_06_duplicate_customer(self):
        a = B.create_lead(self.c, "X@Example.invalid", "S"); b = B.create_lead(self.c, "x@example.invalid", "S")
        self.assertEqual(a[0], b[0]); self.assertEqual((a[1], b[1]), (True, False))
class Pay(unittest.TestCase):
    def test_T_PAY_01_partial_then_full(self):
        p, c = db(); seed(c); P.process(c, "D1", ev("E1", amount=40)); self.assertEqual(row(c)[:2], ("INVOICE", 40))
        P.process(c, "D2", ev("E2", amount=60)); self.assertEqual(row(c)[:2], ("PAYMENT", 100))
    def test_T_PAY_02_overpay_held(self):
        p, c = db(); seed(c); P.process(c, "D1", ev("E1", amount=130)); self.assertEqual(row(c), ("PAYMENT", 100, 0, 30))
    def test_T_PAY_03_refund_limit(self):
        p, c = db(); seed(c); P.process(c, "D1", ev("E1", amount=100))
        self.assertEqual(P.process(c, "D2", ev("E2", "refund.requested", amount=70))[0], 200)
        self.assertEqual(P.process(c, "D3", ev("E3", "refund.requested", amount=31))[0], 422); self.assertEqual(row(c)[2], 70)
    def test_T_PAY_04_cost_overrun_and_cancel_rules(self):
        p, c = db(); seed(c, quote=30, to_state="QUOTE"); c.execute("BEGIN")
        self.assertEqual(B.margin_flag(c, "O1"), "COST_OVERRUN"); B.advance(c, "O1", "CANCELLED")
        with self.assertRaises(B.RuleViolation): B.apply_payment(c, "O1", 10)
        c.execute("ROLLBACK")
        p2, c2 = db(); seed(c2, to_state="DELIVERY"); c2.execute("BEGIN")
        with self.assertRaises(B.RuleViolation) as e: B.advance(c2, "O1", "CANCELLED")
        self.assertEqual(e.exception.code, "TOO_LATE_TO_CANCEL")
class Syn(unittest.TestCase):
    def test_T_SYN_01_metadata_present(self):
        p, c = db(); seed(c); self.assertEqual(c.execute("SELECT environment,synthetic,scenario_id FROM orders").fetchone(), ("SIMULATION", 1, "S-1"))
        self.assertEqual(c.execute("SELECT environment,synthetic,scenario_id FROM customers").fetchone(), ("SIMULATION", 1, "S-1"))
        with self.assertRaises(sqlite3.IntegrityError): c.execute("INSERT INTO orders(id,state,environment,synthetic) VALUES('x','LEAD','SIMULATION',1)")
    def test_T_SYN_02_revenue_never_real(self):
        p, c = db(); seed(c); P.process(c, "D1", ev("E1", amount=100)); r = B.revenue_report(c)
        self.assertEqual((r["REAL_REVENUE"], r["SYNTHETIC_REVENUE"]), (0, 100)); self.assertIn("SYNTHETIC", r["label"])
class Perm(unittest.TestCase):
    def test_T_PERM_01_gated_actions(self):
        for a in ("SEND", "PAYMENT", "CONTRACT", "DEPLOY", "DELETE", "PUBLISH", "EXECUTE_EXTERNAL"):
            with self.assertRaises(PM.ApprovalRequired): PM.authorize(a)
            with self.assertRaises(PM.ApprovalRequired): PM.authorize(a, {"action": "OTHER", "by": "USER"})
            with self.assertRaises(PM.ApprovalRequired): PM.authorize(a, {"action": a, "by": "AGENT"})
    def test_T_PERM_02_auto_and_unknown(self):
        self.assertTrue(PM.authorize("READ")); self.assertTrue(PM.authorize("EXECUTE_LOCAL"))
        with self.assertRaises(PM.ApprovalRequired): PM.authorize("MYSTERY")
class Bak(unittest.TestCase):
    def test_T_BAK_01_restore_identical(self):
        p, c = db(); seed(c); P.process(c, "D1", ev("E1", amount=60)); bp = p + ".bak"
        b = sqlite3.connect(bp); c.backup(b); b.close(); os.remove(p)
        for x in (p + "-wal", p + "-shm"):
            if os.path.exists(x): os.remove(x)
        shutil.copy(bp, p); c2 = P.connect(p); self.assertEqual(row(c2)[1], 60); self.assertEqual(P.process(c2, "D1", ev("E1", amount=60))[1], "duplicate_delivery")
    def test_T_BAK_02_corruption_detected(self):
        p, c = db(); seed(c); c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); c.close()
        with open(p, "rb") as f: data = bytearray(f.read())
        data[4096:4196] = os.urandom(100)
        with open(p, "wb") as f: f.write(data)
        try:
            cx = sqlite3.connect(p); r = cx.execute("PRAGMA integrity_check").fetchall(); cx.close(); ok = r == [("ok",)]
        except sqlite3.DatabaseError: ok = False
        self.assertFalse(ok)

class Http(unittest.TestCase):
    def setUp(self):
        self.p, c = db(); seed(c); c.close(); self.srv = make_server(self.p, {"shopify": SECRET, "github": SECRET, "stripe": SECRET})
        self.u = f"http://127.0.0.1:{self.srv.server_address[1]}/webhook/"
    def tearDown(self): self.srv.shutdown(); self.srv.server_close()
    def paid(self): c = P.connect(self.p); v = row(c)[1]; c.close(); return v
    def test_T_HTTP_01_real_http_each_provider(self):
        for i, prov in enumerate(("shopify", "github", "stripe")):
            body = ev(f"E{i}", amount=10); h = S.sign(prov, SECRET, body); h["X-Shopify-Webhook-Id"] = h["X-GitHub-Delivery"] = f"D{i}"
            self.assertEqual(post(self.u + prov, body, h), (200, "applied"))
        self.assertEqual(self.paid(), 30)
    def test_T_HTTP_02_bad_or_missing_signature_no_effect(self):
        body = ev("E1", amount=10)
        self.assertEqual(post(self.u + "shopify", body, {})[0], 401)
        self.assertEqual(post(self.u + "shopify", body, S.sign("shopify", "wrong", body))[0], 401)
        self.assertEqual(post(self.u + "nope", body, {})[0], 404); self.assertEqual(self.paid(), 0)
    def test_T_HTTP_03_concurrent_duplicates_one_effect(self):
        body = ev("E1", amount=10); h = S.sign("shopify", SECRET, body); h["X-Shopify-Webhook-Id"] = "D1"; out = []
        def go(): out.append(post(self.u + "shopify", body, h))
        for _ in range(3):                                   # retry on 503 like a real sender would
            ts = [threading.Thread(target=go) for _ in range(8)]; [t.start() for t in ts]; [t.join() for t in ts]
            if all(o[0] != 503 for o in out): break
            out[:] = [o for o in out if o[0] != 503]
        self.assertEqual(self.paid(), 10)
        self.assertTrue(all(o[1] in ("applied", "duplicate_delivery") for o in out), out)
        self.assertEqual(sum(1 for o in out if o[1] == "applied"), 1)
if __name__ == "__main__": unittest.main()
