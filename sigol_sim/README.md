# SIGOL AUTONOMOUS SIMULATOR v1.0.0 (E1 cap)
Synthetic business-flow + webhook/transaction simulator. Everything is SIMULATION data; nothing contacts external systems.

Run: `python3 -m unittest discover -s sigol_sim_tests -v` · full report incl. traceability + mutation check: `python3 -m sigol_sim.runner` · inventory: `python3 -m sigol_sim.inventory`

## Limits (read first)
- Vendor docs (Shopify/GitHub/Stripe/SQLite/OWASP/AWS) were NOT fetched: proxy blocked them. Signature schemes and dedupe keys come from model memory -> **E1 only, not E2**.
- Tests were written and run by the same agent: **no independent validation (NOT_PERFORMED)**.
- Not covered: network faults against real services, queue backlog/worker failure (no queue implemented), performance/load, backup *failure* paths, version-compat errors, external-service outage, DB corruption beyond detection.
- No real customers, payments, or revenue. REAL_REVENUE is always 0.
