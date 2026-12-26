"""PHASE 04: requirements with traceability. SOURCE status is honest: the official pages were not fetchable here
(proxy allowlist), so every source is UNKNOWN/not-fetched and evidence is capped at E1."""
REQS = [
 # id, category, requirement, source_id, test ids
 ("REQ-01","SECURITY","Verify signature over the RAW body with each provider's own scheme","SRC-SHOPIFY,SRC-GITHUB,SRC-STRIPE",["T-SIG-01","T-SIG-02","T-HTTP-01"]),
 ("REQ-02","SECURITY","Constant-time comparison; malformed/missing signature fails closed","SRC-OWASP",["T-SIG-03","T-HTTP-02"]),
 ("REQ-03","SECURITY","Replay outside tolerance window is rejected (timestamped scheme)","SRC-STRIPE",["T-SIG-04"]),
 ("REQ-04","DATA_INTEGRITY","Same delivery re-sent -> exactly one effect","SRC-SHOPIFY",["T-IDEM-01","T-HTTP-03"]),
 ("REQ-05","DATA_INTEGRITY","Same source event via different delivery id -> exactly one effect","SRC-SHOPIFY",["T-IDEM-02"]),
 ("REQ-06","DATA_INTEGRITY","Same delivery id with different payload -> conflict, no effect","SRC-UNKNOWN",["T-IDEM-03"]),
 ("REQ-07","RELIABILITY","Crash mid-transaction leaves no partial state; retry applies exactly once","SRC-SQLITE",["T-ATOM-01","T-ATOM-02"]),
 ("REQ-08","RECOVERY","Hard process kill before commit loses nothing committed and creates no duplicate","SRC-SQLITE",["T-KILL-01"]),
 ("REQ-09","RELIABILITY","DB lock -> retryable 503, later succeeds, no duplicate","SRC-SQLITE",["T-LOCK-01"]),
 ("REQ-10","RELIABILITY","Out-of-order event deferred then dead-lettered after bounded attempts","SRC-AWS-BUILDERS",["T-ORD-01","T-DLQ-01"]),
 ("REQ-11","RELIABILITY","Retry schedule capped and bounded (no retry storm)","SRC-AWS-BUILDERS",["T-RETRY-01"]),
 ("REQ-12","DATA_INTEGRITY","Transactional outbox: outbox row exists iff effect committed","SRC-OUTBOX-PATTERN",["T-OUTBOX-01"]),
 ("REQ-13","BUSINESS","Business-flow guards (stale quote, no approval, over-contract, unqualified, illegal jump)","SRC-INTERNAL",["T-BIZ-01","T-BIZ-02","T-BIZ-03","T-BIZ-04","T-BIZ-05"]),
 ("REQ-14","BUSINESS","Partial / over payment, refund limit, cost overrun, cancel rules","SRC-INTERNAL",["T-PAY-01","T-PAY-02","T-PAY-03","T-PAY-04"]),
 ("REQ-15","COMPLIANCE","Synthetic data carries environment/synthetic/scenario; synthetic revenue never reported as real","SRC-INTERNAL",["T-SYN-01","T-SYN-02"]),
 ("REQ-16","SECURITY","Actions SEND/PAYMENT/CONTRACT/DEPLOY/DELETE need explicit approval; fail closed","SRC-INTERNAL",["T-PERM-01","T-PERM-02"]),
 ("REQ-17","RECOVERY","Backup restores to an identical state; corrupted copy is detected","SRC-SQLITE",["T-BAK-01","T-BAK-02"]),
 ("REQ-18","DATA_INTEGRITY","Duplicate customer/inquiry maps to one record","SRC-INTERNAL",["T-BIZ-06"]),
]
