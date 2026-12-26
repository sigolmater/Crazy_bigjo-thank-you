"""MOD-02 / SEC-05: X.509 chain validation (expiry, issuer link, CA flag, algorithm, revocation)."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Iterable, Optional
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

ALLOWED_HASH = {"sha256", "sha384", "sha512"}


class CertError(Exception):
    pass


def _verify_sig(child: x509.Certificate, issuer: x509.Certificate) -> None:
    h = child.signature_hash_algorithm
    if h is None or h.name not in ALLOWED_HASH:
        raise CertError(f"weak/unsupported signature hash: {getattr(h, 'name', None)}")
    pub = issuer.public_key()
    try:
        if isinstance(pub, ec.EllipticCurvePublicKey):
            pub.verify(child.signature, child.tbs_certificate_bytes, ec.ECDSA(h))
        elif isinstance(pub, rsa.RSAPublicKey):
            if pub.key_size < 2048:
                raise CertError("RSA key < 2048")
            pub.verify(child.signature, child.tbs_certificate_bytes, padding.PKCS1v15(), h)
        else:
            raise CertError("unsupported issuer key type")
    except CertError:
        raise
    except Exception as e:
        raise CertError(f"bad signature: {e!r}")


def validate_chain(chain: list[x509.Certificate], trusted_roots: Iterable[x509.Certificate],
                   revoked_serials: Optional[set[int]] = None,
                   now: Optional[datetime] = None, max_len: int = 5) -> x509.Certificate:
    """chain = [leaf, ..., intermediate]. Returns leaf if the chain anchors in a trusted root."""
    revoked_serials = revoked_serials or set()
    now = now or datetime.now(timezone.utc)
    if not chain or len(chain) > max_len:
        raise CertError("empty or too-long chain")
    roots = list(trusted_roots)
    full = list(chain)
    for i, c in enumerate(full):
        if not (c.not_valid_before_utc <= now <= c.not_valid_after_utc):
            raise CertError(f"cert {i} outside validity period")
        if c.serial_number in revoked_serials:
            raise CertError(f"cert {i} revoked")
        if i > 0:
            bc = _bc(c)
            if not (bc and bc.ca):
                raise CertError(f"cert {i} is not a CA")
    for i in range(len(full) - 1):
        if full[i].issuer != full[i + 1].subject:
            raise CertError(f"issuer mismatch at {i}")
        _verify_sig(full[i], full[i + 1])
    top = full[-1]
    for r in roots:
        if top.issuer == r.subject:
            if not (r.not_valid_before_utc <= now <= r.not_valid_after_utc) or r.serial_number in revoked_serials:
                continue
            bc = _bc(r)
            if not (bc and bc.ca):
                continue
            try:
                _verify_sig(top, r)
                return full[0]
            except CertError:
                continue
    raise CertError("chain does not anchor in a trusted root")


def _bc(c):
    try:
        return c.extensions.get_extension_for_class(x509.BasicConstraints).value
    except x509.ExtensionNotFound:
        return None
