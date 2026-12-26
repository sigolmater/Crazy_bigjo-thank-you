"""PHASE 06: business flow. Pure functions over a sqlite connection; caller owns the transaction."""
import json
STATES = ["LEAD","QUALIFICATION","CONSULTATION","QUOTE","APPROVAL","CONTRACT","ORDER","DELIVERY",
          "ACCEPTANCE","INVOICE","PAYMENT","SUPPORT","RETENTION"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, email TEXT UNIQUE, qualified INTEGER DEFAULT 0,
  environment TEXT NOT NULL, synthetic INTEGER NOT NULL, scenario_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, customer_id INTEGER, state TEXT NOT NULL,
  quote_amount INTEGER DEFAULT 0, quote_version INTEGER DEFAULT 0, approved_version INTEGER DEFAULT -1,
  approved_amount INTEGER DEFAULT 0, cost INTEGER DEFAULT 0, paid INTEGER DEFAULT 0, refunded INTEGER DEFAULT 0,
  held_overpay INTEGER DEFAULT 0, cancelled INTEGER DEFAULT 0,
  environment TEXT NOT NULL, synthetic INTEGER NOT NULL, scenario_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(delivery_id TEXT PRIMARY KEY, source_event_id TEXT UNIQUE, payload_hash TEXT,
  status TEXT, attempts INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, body TEXT, sent INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS dlq(id INTEGER PRIMARY KEY AUTOINCREMENT, delivery_id TEXT, reason TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT, action TEXT, detail TEXT);
"""
class RuleViolation(Exception):
    def __init__(self, code): super().__init__(code); self.code = code

def meta(scenario_id): return ("SIMULATION", 1, scenario_id)

def audit(c, actor, action, **d): c.execute("INSERT INTO audit(actor,action,detail) VALUES(?,?,?)", (actor, action, json.dumps(d, sort_keys=True)))

def create_lead(c, email, scenario_id, qualified=True):
    r = c.execute("SELECT id FROM customers WHERE email=?", (email.lower(),)).fetchone()
    if r: return r[0], False                      # duplicate customer/inquiry -> same record
    cur = c.execute("INSERT INTO customers(email,qualified,environment,synthetic,scenario_id) VALUES(?,?,?,?,?)",
                    (email.lower(), int(qualified), *meta(scenario_id)))
    return cur.lastrowid, True

def create_order(c, oid, customer_id, scenario_id, cost=0):
    cust = c.execute("SELECT qualified FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not cust or not cust[0]: raise RuleViolation("UNQUALIFIED_CUSTOMER")
    c.execute("INSERT INTO orders(id,customer_id,state,cost,environment,synthetic,scenario_id) VALUES(?,?,?,?,?,?,?)",
              (oid, customer_id, "LEAD", cost, *meta(scenario_id)))

def _o(c, oid):
    r = c.execute("SELECT state,quote_amount,quote_version,approved_version,approved_amount,cost,paid,refunded,cancelled FROM orders WHERE id=?", (oid,)).fetchone()
    if not r: raise RuleViolation("UNKNOWN_ORDER")
    return dict(zip("state quote ver appver appamt cost paid refunded cancelled".split(), r))

def set_quote(c, oid, amount):                    # any change bumps version, invalidating prior approval
    o = _o(c, oid)
    if o["cancelled"]: raise RuleViolation("CANCELLED")
    c.execute("UPDATE orders SET quote_amount=?, quote_version=quote_version+1 WHERE id=?", (amount, oid))

def approve(c, oid, version, actor="USER"):
    o = _o(c, oid)
    if version != o["ver"]: raise RuleViolation("STALE_QUOTE")
    c.execute("UPDATE orders SET approved_version=?, approved_amount=? WHERE id=?", (version, o["quote"], oid))
    audit(c, actor, "approve", order=oid, version=version, amount=o["quote"])

def advance(c, oid, to, **ctx):
    o = _o(c, oid)
    if o["cancelled"]: raise RuleViolation("CANCELLED")
    i = STATES.index(o["state"])
    if to == "CANCELLED":
        if i >= STATES.index("DELIVERY"): raise RuleViolation("TOO_LATE_TO_CANCEL")
        c.execute("UPDATE orders SET cancelled=1 WHERE id=?", (oid,)); return
    if to not in STATES or STATES.index(to) != i + 1: raise RuleViolation("ILLEGAL_TRANSITION")
    if to in ("CONTRACT", "ORDER", "DELIVERY") and o["appver"] != o["ver"]: raise RuleViolation("NO_VALID_APPROVAL")
    if to == "CONTRACT" and ctx.get("amount", o["quote"]) > o["appamt"]: raise RuleViolation("CONTRACT_OVER_APPROVED")
    if to == "PAYMENT": raise RuleViolation("PAYMENT_ONLY_VIA_EVENT")
    c.execute("UPDATE orders SET state=? WHERE id=?", (to, oid))

def apply_payment(c, oid, amount):
    o = _o(c, oid)
    if o["cancelled"]: raise RuleViolation("CANCELLED")
    if o["state"] not in ("INVOICE", "PAYMENT"): raise RuleViolation("PAYMENT_BEFORE_INVOICE")   # out-of-order
    if amount <= 0: raise RuleViolation("BAD_AMOUNT")
    due = o["quote"] - o["paid"]
    if amount > due:                               # overpayment: apply due part, hold excess, never silently accept
        c.execute("UPDATE orders SET paid=paid+?, held_overpay=held_overpay+? WHERE id=?", (due, amount - due, oid))
        paid = o["paid"] + due
    else:
        c.execute("UPDATE orders SET paid=paid+? WHERE id=?", (amount, oid)); paid = o["paid"] + amount
    if paid >= o["quote"]: c.execute("UPDATE orders SET state='PAYMENT' WHERE id=?", (oid,))

def refund(c, oid, amount):
    o = _o(c, oid)
    if o["refunded"] + amount > o["paid"]: raise RuleViolation("REFUND_OVER_PAID")
    c.execute("UPDATE orders SET refunded=refunded+? WHERE id=?", (amount, oid))

def margin_flag(c, oid):
    o = _o(c, oid)
    return "COST_OVERRUN" if o["cost"] > o["quote"] else "OK"

def revenue_report(c):
    """Synthetic revenue is NEVER reported as real revenue."""
    synth = c.execute("SELECT COALESCE(SUM(paid-refunded),0) FROM orders WHERE synthetic=1").fetchone()[0]
    real = c.execute("SELECT COALESCE(SUM(paid-refunded),0) FROM orders WHERE synthetic=0").fetchone()[0]
    return {"REAL_REVENUE": real, "SYNTHETIC_REVENUE": synth, "label": "SYNTHETIC (environment=SIMULATION)"}
