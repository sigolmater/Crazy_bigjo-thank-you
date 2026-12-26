"""MOD-07/08 / SEC-02, SEC-04: key release requires LEDGER_VERIFIED; KMS is an interface.
LocalDevKMS is a DEV-ONLY stand-in; a real HSM/KMS adapter is BLOCKED (needs real environment)."""
from __future__ import annotations
import os
from abc import ABC, abstractmethod
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .states import Session, S


class KeyReleaseDenied(Exception):
    pass


class KMS(ABC):
    @abstractmethod
    def release(self, key_id: str, context: dict) -> bytes: ...


class LocalDevKMS(KMS):
    DEV_ONLY = True
    def __init__(self): self._keys: dict[str, bytes] = {}
    def release(self, key_id: str, context: dict) -> bytes:
        return self._keys.setdefault(key_id, AESGCM.generate_key(bit_length=256))


def release_key(session: Session, kms: KMS, key_id: str, context: dict) -> bytes:
    if session.state != S.LEDGER_VERIFIED:       # SEC-04: hard state gate
        raise KeyReleaseDenied(f"state {session.state.value} != LEDGER_VERIFIED")
    key = kms.release(key_id, context)
    session.to(S.KEY_RELEASED)
    return key
