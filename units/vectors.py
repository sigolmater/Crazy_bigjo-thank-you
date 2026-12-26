"""Stage 2 (vectorization) baselines. M0: hashed char-ngram (high-dim, learned-free). M2: engineered 25-dim keyboard-coordinate vector."""
import zlib
import numpy as np
from .hangul import decompose
from .core import KEYPOS, key_of


def ngram_vec(s: str, D: int) -> np.ndarray:
    s = s.lower(); v = np.zeros(D, dtype=np.float32)
    for n in (1, 2, 3):
        for i in range(len(s) - n + 1):
            v[zlib.crc32(s[i:i + n].encode()) % D] += 1.0
    nrm = np.linalg.norm(v); return v / nrm if nrm else v


def cad_vec(s: str, slots: int = 12) -> np.ndarray:
    """Interpretable engineered vector: for each of the first 12 jamo/letters its keyboard (x,y); + length. 25 dims."""
    j = decompose(s) if any('가' <= c <= '힣' for c in s) else list(s.lower())
    v = np.zeros(slots * 2 + 1, dtype=np.float32)
    for i, ch in enumerate(j[:slots]):
        k = key_of(ch)
        if k: x, y = KEYPOS[k]; v[2 * i], v[2 * i + 1] = x / 10.0, (y + 1) / 3.0
    v[-1] = min(len(j), slots) / slots
    return v


class Index:
    def __init__(self, forms: list[tuple[str, str]], D: int):
        self.ids, self.forms, self.D = [t for t, _ in forms], [f for _, f in forms], D
        self.M = np.stack([ngram_vec(f, D) for f in self.forms])          # (N, D)
        self.C = np.stack([cad_vec(f) for f in self.forms])                # (N, 25)
        self.Mj = np.stack([ngram_vec("".join(decompose(f)), D) for f in self.forms])   # control: n-gram over JAMO

    def nearest_ngram(self, q: str) -> str: return self.ids[int(np.argmax(self.M @ ngram_vec(q, self.D)))]
    def nearest_cad(self, q: str) -> str: return self.ids[int(np.argmin(((self.C - cad_vec(q)) ** 2).sum(1)))]

    def nearest_ngram_jamo(self, q: str) -> str: return self.ids[int(np.argmax(self.Mj @ ngram_vec("".join(decompose(q)), self.D)))]
