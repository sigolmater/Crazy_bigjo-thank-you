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
