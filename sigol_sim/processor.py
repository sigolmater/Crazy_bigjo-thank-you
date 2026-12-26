"""PHASE 07/08: transactional webhook processor: idempotent, atomic, outbox + DLQ, fault hooks."""
import hashlib, json, os, sqlite3
from . import business as B

MAX_ATTEMPTS = 3

def connect(path, timeout=0.2):
    c = sqlite3.connect(path, timeout=timeout, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON")
    c.executescript(B.SCHEMA); return c

class Crash(Exception): pass

def _fault(point, faults):
    if faults and point in faults:
        if faults[point] == "exit": os._exit(137)       # real process kill (used in subprocess tests)
        raise Crash(point)

def process(c, delivery_id, body: bytes, faults=None):
    """returns (http_status, outcome). Exactly-once effect per source_event_id."""
    ph = hashlib.sha256(body).hexdigest()
    try: ev = json.loads(body)
    except Exception: return 400, "bad_json"
    src = ev.get("event_id")
    if not src: return 400, "missing_event_id"
    delivery_id = delivery_id or "src:" + src
    try:
        c.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError:
        return 503, "db_locked_retry"
    try:
        row = c.execute("SELECT payload_hash,status,attempts FROM events WHERE delivery_id=?", (delivery_id,)).fetchone()
        if row:
            c.execute("ROLLBACK")
            if row[0] != ph: return 409, "payload_conflict"
            return 200, "duplicate_delivery"
        if c.execute("SELECT 1 FROM events WHERE source_event_id=? AND status='done'", (src,)).fetchone():
            c.execute("INSERT INTO events(delivery_id,source_event_id,payload_hash,status) VALUES(?,NULL,?,'duplicate')", (delivery_id, ph))
            c.execute("COMMIT"); return 200, "duplicate_event"
        try:
            c.execute("SAVEPOINT s")
            _apply(c, ev, faults)
            c.execute("RELEASE s")
        except B.RuleViolation as e:
            c.execute("ROLLBACK TO s"); c.execute("RELEASE s")
            prev = c.execute("SELECT attempts FROM events WHERE source_event_id=? AND status='deferred'", (src,)).fetchone()
            n = (prev[0] if prev else 0) + 1
            if prev: c.execute("DELETE FROM events WHERE source_event_id=? AND status='deferred'", (src,))
            if n >= MAX_ATTEMPTS:
                c.execute("INSERT INTO events(delivery_id,source_event_id,payload_hash,status,attempts) VALUES(?,?,?,'dead',?)", (delivery_id + "#dead", src, ph, n))
                c.execute("INSERT INTO dlq(delivery_id,reason,body) VALUES(?,?,?)", (delivery_id, e.code, body.decode()))
                c.execute("COMMIT"); return 200, "dead_lettered:" + e.code
            c.execute("INSERT INTO events(delivery_id,source_event_id,payload_hash,status,attempts) VALUES(?,?,?,'deferred',?)", (delivery_id + f"#a{n}", src, ph, n))
            c.execute("COMMIT"); return 422, "deferred:" + e.code
        _fault("before_event_row", faults)
        c.execute("INSERT INTO events(delivery_id,source_event_id,payload_hash,status) VALUES(?,?,?,'done')", (delivery_id, src, ph))
        c.execute("INSERT INTO outbox(topic,body) VALUES(?,?)", ("event.applied", json.dumps({"event_id": src})))
        _fault("before_commit", faults)
        c.execute("COMMIT"); return 200, "applied"
    except Crash:
        c.execute("ROLLBACK"); raise
    except Exception:
        if c.in_transaction: c.execute("ROLLBACK")
        raise

def _apply(c, ev, faults):
    t = ev.get("type")
    if t == "payment.received":
        B.apply_payment(c, ev["order_id"], int(ev["amount"]))
        _fault("after_payment_write", faults)
    elif t == "refund.requested":
        B.refund(c, ev["order_id"], int(ev["amount"]))
    else:
        raise B.RuleViolation("UNKNOWN_EVENT_TYPE")

def backoff_schedule(n, base=1.0, cap=30.0, jitter=lambda i: 0.0):
    """capped exponential backoff; bounded total attempts (retry-storm control)."""
    return [min(cap, base * 2 ** i) + jitter(i) for i in range(n)]
