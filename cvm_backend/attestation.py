"""MOD-03/04/05 / SEC-01: evidence is accepted only if its signature verifies against a
validated certificate chain. There is no caller-supplied 'signature_verified' flag."""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from .certs import validate_chain, CertError


class AttestationError(Exception):
    pass


@dataclass
class Policy:
    allowed_measurements: set[str]
    min_tcb: int
    advisory_denylist: set[str] = field(default_factory=set)
    trusted_roots: list = field(default_factory=list)
    revoked_serials: set[int] = field(default_factory=set)


def canonical(report: dict) -> bytes:
    return json.dumps(report, sort_keys=True, separators=(",", ":")).encode()


def verify_evidence(evidence: dict, policy: Policy, expected_nonce: str,
                    kind: str, now: Optional[datetime] = None) -> dict:
    """evidence = {report:{...}, signature:hex, chain:[pem,...]}. Raises on ANY problem."""
    try:
        report, sig = evidence["report"], bytes.fromhex(evidence["signature"])
        chain = [x509.load_pem_x509_certificate(p.encode()) for p in evidence["chain"]]
        leaf = validate_chain(chain, policy.trusted_roots, policy.revoked_serials, now)
        pub = leaf.public_key()
        if not isinstance(pub, ec.EllipticCurvePublicKey):
            raise AttestationError("leaf key must be EC")
        pub.verify(sig, canonical(report), ec.ECDSA(hashes.SHA384()))
    except AttestationError:
        raise
    except (CertError, KeyError, ValueError, TypeError) as e:
        raise AttestationError(f"evidence rejected: {e!r}")
    except Exception as e:
        raise AttestationError(f"signature invalid: {e!r}")
    if report.get("kind") != kind:
        raise AttestationError("wrong evidence kind")
    if report.get("nonce") != expected_nonce:
        raise AttestationError("nonce mismatch (replay?)")
    if report.get("measurement") not in policy.allowed_measurements:
        raise AttestationError("measurement not allowed")
    if not isinstance(report.get("tcb"), int) or report["tcb"] < policy.min_tcb:
        raise AttestationError("TCB below minimum")
    hit = set(report.get("advisories", [])) & policy.advisory_denylist
    if hit:
        raise AttestationError(f"denied advisories present: {sorted(hit)}")
    return report
