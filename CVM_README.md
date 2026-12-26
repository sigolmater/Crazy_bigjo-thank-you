# SIGOL CVM — status (honest)

| Part | Status | Evidence |
|---|---|---|
| `cvm_backend` state machine, cert-chain, attestation signature, RFC 9162 Merkle, key-release gate, assembler + static checker, FastAPI | CONFIRMED (unit) | `python3 -m pytest cvm_tests` → 30 passed |
| SEC-01,03,04,05,06 | CONFIRMED (unit, synthetic PKI) | tests above |
| SEC-02 real HSM/KMS | BLOCKED | `LocalDevKMS` is DEV_ONLY; needs real HSM/KMS |
| SEC-07 real CVM (SEV-SNP / NVIDIA CC), real vendor cert roots/SPDM | BLOCKED | needs real hardware/vendor evidence formats |
| GPT code generation (OpenAI API) | NOT IMPLEMENTED | needs API key + approval; assembler currently bundles audited sources |
| `android-app` | DESIGNED | no Android SDK here; never built. Hilt/Room/DataStore/Keystore not added yet |

MOD-01..10 numbering is an assumption (original manual not available).
Run: `pip install fastapi httpx cryptography pytest && python3 -m pytest cvm_tests`

## Browser-verifiable items (Chromium E2E: `pip install uvicorn; node cvm_tests/e2e_browser.js`)
| Item | Status | Evidence |
|---|---|---|
| Module Builder flow (load/select/assemble/fail-closed) | CONFIRMED | E2E |
| SEC-06 ledger verified **in the browser** (WebCrypto SHA-256, RFC 9162 inclusion + consistency, forged root rejected, agrees with Python verifier) | CONFIRMED | E2E, 7 entries, all indices |
| PET-Mirror UI: ACT / VERIFY / ASK, original preserved, user-confirmed learning, no forced guess | CONFIRMED | E2E |
| PWA: manifest, icons, service worker, offline shell, API never cached (offline => ERROR) | CONFIRMED (installability criteria met; actual "Add to Home screen" UI not exercised) | E2E |
| Generation repair loop (generate -> static check -> feedback -> repair / reject) | CONFIRMED with fake provider | pytest |
| Real STT recognition (Web Speech API) | UNVERIFIED | API present in Chromium, button wired; needs mic + speech service |
| Real LLM provider (OpenAI) | BLOCKED | `/generate` returns 503; needs key + approval |
| Kotlin/Compose APK | DESIGNED | needs Android SDK; PWA is the browser-verified substitute |
| SEC-02 real HSM/KMS, SEC-07 real CVM, vendor cert roots | BLOCKED | browser cannot substitute real hardware |

Ledger is in-memory (restart loses it): production needs durable storage + signed tree heads.

## Layered workspace (`layers/`, page `/layers`)
Photoshop-style work separation. CONFIRMED (VIRTUAL): `python3 -m pytest layers_tests` (12) + 3 browser scenarios.
Rules: write only to own layer; read only lower layers; evidence refs cap the grade (weakest link) while context refs do not; non-destructive revisions; hidden != deleted; lock; hash-chained history.
Limits: state is in-memory (resets on restart); the seeded workspace is a recorded sample of this session's work, not live-linked to the repo.

## Units (stage-1 symbolic separation → stage-2 vectors) — `units/`
Numbered frozen routine units U-001..U-013 (LEGO-style, type-checked assembly, hash-frozen), jamo/keyboard/layout/phonetic/filler/nuance units, benchmark vs vector baselines with a control group and pre-registered criteria.
Verdicts and limits: see `units/TECH.md` (generated from `units/bench_results.json`). `python3 -m units.bench` reproduces (~25 s); `python3 -m pytest units_tests`.
Synthetic error data only; real STT/keyboard logs UNVERIFIED.
