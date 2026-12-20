"""Per-provider webhook signature schemes.
SOURCE STATUS: scheme details below come from model training knowledge; the official pages could NOT be fetched
in this session (network allowlist). Treat as E1 (self-tested) until checked against the vendor docs."""
import base64, hashlib, hmac, time

STRIPE_TOLERANCE = 300

def _hmac(secret, msg):
    return hmac.new(secret.encode(), msg, hashlib.sha256).digest()

def sign(provider, secret, body: bytes, now=None):
    """Return headers a provider would send for raw `body`."""
    if provider == "shopify":      # base64(HMAC-SHA256(raw body))
        return {"X-Shopify-Hmac-Sha256": base64.b64encode(_hmac(secret, body)).decode()}
    if provider == "github":       # "sha256=" + hex
        return {"X-Hub-Signature-256": "sha256=" + _hmac(secret, body).hex()}
    if provider == "stripe":       # t=ts,v1=hex(HMAC(ts + "." + body))
        ts = int(now if now is not None else time.time())
        return {"Stripe-Signature": f"t={ts},v1=" + _hmac(secret, str(ts).encode() + b"." + body).hex()}
    raise ValueError(provider)

def verify(provider, secret, body: bytes, headers, now=None):
    """True only if signature valid over the RAW body. constant-time compare. Fails closed."""
    try:
        h = {k.lower(): v for k, v in headers.items()}
        if provider == "shopify":
            got = h["x-shopify-hmac-sha256"].encode()
            exp = base64.b64encode(_hmac(secret, body))
            return hmac.compare_digest(got, exp)
        if provider == "github":
            got = h["x-hub-signature-256"].encode()
            exp = ("sha256=" + _hmac(secret, body).hex()).encode()
            return hmac.compare_digest(got, exp)
        if provider == "stripe":
            parts = dict(p.split("=", 1) for p in h["stripe-signature"].split(","))
            ts = int(parts["t"])
            if abs((now if now is not None else time.time()) - ts) > STRIPE_TOLERANCE:
                return False
            exp = _hmac(secret, str(ts).encode() + b"." + body).hex().encode()
            return hmac.compare_digest(parts["v1"].encode(), exp)
    except Exception:
        return False
    return False

def delivery_id(provider, headers):
    h = {k.lower(): v for k, v in headers.items()}
    return {"shopify": h.get("x-shopify-webhook-id"), "github": h.get("x-github-delivery"),
            "stripe": None}.get(provider)   # stripe: event id in body is the dedupe key
