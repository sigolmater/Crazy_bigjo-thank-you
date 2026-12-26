# SIGOL REAL-WORLD EVIDENCE REGISTER (fetched 2026-12-20; page sha256 prefixes: shopify/github/stripe/sqlite = ee0a525dd3f2e7c1 9bde21592c7dd4d0 ed9d75a68da8c4bb b65dc308fd9e0ce4 )

| SOURCE | URL | Checked against official page | Result |
|---|---|---|---|
| SRC-SHOPIFY | https://shopify.dev/docs/apps/build/webhooks/subscribe/https | base64 HMAC in X-Shopify-Hmac-Sha256, raw body, constant-time compare, dedupe by X-Shopify-Webhook-Id, retries keep same id | MATCHES code (REQ-01,02,04) |
| SRC-GITHUB | https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries | X-Hub-Signature-256, hex, "sha256=" prefix, constant-time compare required | MATCHES (REQ-01,02). X-GitHub-Delivery header NOT on this page: delivery-id use = UNVERIFIED |
| SRC-STRIPE | https://docs.stripe.com/webhooks | Stripe-Signature header, raw body required, 5-minute tolerance, dedupe by event ID, do not rely on event order | tolerance/raw body/event-ID/ordering MATCH (REQ-03,05,10). Exact "t=,v1=" signed-payload format NOT on this page: UNVERIFIED (self-implemented format) |
| SRC-SQLITE | https://sqlite.org/lang_transaction.html | BEGIN IMMEDIATE may fail with SQLITE_BUSY if another writer is active; ROLLBACK | MATCHES lock behaviour (REQ-07,09) |
| SRC-OWASP, SRC-AWS-BUILDERS, SRC-OUTBOX-PATTERN | not fetched | - | UNKNOWN. REQ-10/11/12 stay E1 |

Evidence levels: REQ-01,02,04 (shopify/github parts), 03,05,07,09 = **E2**. REQ-01 Stripe format, REQ-10,11,12 = **E1**. REQ-06,08,13-18 = E1 (internal rules/own tests).
Nothing here is E3+ (no independent validator, no real provider deliveries, no production observation).
