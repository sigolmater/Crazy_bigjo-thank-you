"""MOD-06 / SEC-06: RFC 9162 (v2) / RFC 6962 Merkle tree with inclusion + consistency proofs."""
from hashlib import sha256


def H_leaf(d: bytes) -> bytes: return sha256(b"\x00" + d).digest()
def H_node(l: bytes, r: bytes) -> bytes: return sha256(b"\x01" + l + r).digest()


def _k(n: int) -> int:           # largest power of two < n
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def mth(leaves: list[bytes]) -> bytes:
    n = len(leaves)
    if n == 0:
        return sha256(b"").digest()
    if n == 1:
        return H_leaf(leaves[0])
    k = _k(n)
    return H_node(mth(leaves[:k]), mth(leaves[k:]))


def inclusion_proof(m: int, leaves: list[bytes]) -> list[bytes]:
    n = len(leaves)
    if not 0 <= m < n:
        raise ValueError("index out of range")
    if n == 1:
        return []
    k = _k(n)
    if m < k:
        return inclusion_proof(m, leaves[:k]) + [mth(leaves[k:])]
    return inclusion_proof(m - k, leaves[k:]) + [mth(leaves[:k])]


def verify_inclusion(leaf_data: bytes, index: int, size: int, proof: list[bytes], root: bytes) -> bool:
    if not 0 <= index < size:
        return False
    fn, sn, r = index, size - 1, H_leaf(leaf_data)
    for p in proof:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = H_node(p, r)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1; sn >>= 1
        else:
            r = H_node(r, p)
        fn >>= 1; sn >>= 1
    return sn == 0 and r == root


def consistency_proof(m: int, leaves: list[bytes]) -> list[bytes]:
    n = len(leaves)
    if not 0 < m <= n:
        raise ValueError("bad sizes")
    return [] if m == n else _sub(m, leaves, True)


def _sub(m, leaves, b):
    n = len(leaves)
    if m == n:
        return [] if b else [mth(leaves)]
    k = _k(n)
    if m <= k:
        return _sub(m, leaves[:k], b) + [mth(leaves[k:])]
    return _sub(m - k, leaves[k:], False) + [mth(leaves[:k])]


def verify_consistency(first: int, second: int, first_root: bytes, second_root: bytes,
                       proof: list[bytes]) -> bool:
    if first <= 0 or first > second:
        return False
    if first == second:
        return not proof and first_root == second_root
    if not proof:
        return False
    proof = list(proof)
    if first & (first - 1) == 0:
        proof.insert(0, first_root)
    fn, sn = first - 1, second - 1
    while fn & 1:
        fn >>= 1; sn >>= 1
    fr = sr = proof[0]
    for c in proof[1:]:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            fr, sr = H_node(c, fr), H_node(c, sr)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1; sn >>= 1
        else:
            sr = H_node(sr, c)
        fn >>= 1; sn >>= 1
    return sn == 0 and fr == first_root and sr == second_root


class Ledger:
    """Append-only log. Not persistent: production needs durable storage + signed tree heads."""
    def __init__(self): self.leaves: list[bytes] = []
    def append(self, data: bytes) -> int:
        self.leaves.append(data); return len(self.leaves) - 1
    def root(self) -> bytes: return mth(self.leaves)
    def size(self) -> int: return len(self.leaves)
