"""Benchmark: does stage-1 symbolic separation reduce stage-2 vector work without losing accuracy?
All error data is SYNTHETIC. KB/PH/MODE/FILL are modelled by the units (circular by construction);
HELD errors (del/ins/trans/rsub) are NOT modelled by KB/PH/MODE units and test generalisation."""
from __future__ import annotations
import random, time, json, sys
from collections import defaultdict
from .lexicon import LEXICON, FORM2ID
from .hangul import decompose, compose, hangul_to_qwerty, qwerty_to_hangul, KEY2JAMO
from .core import KEYPOS, key_of, kbd_sub, phon_sub, PHON, resolve_word, u005, u013
from .vectors import Index, ngram_vec
from . import stage1

FORMS = [(t["id"], f) for t in LEXICON for f in t["forms"]]
ALL = set(f for _, f in FORMS)
KEYS = "qwertyuiopasdfghjklzxcvbnm"
JAMO_FOR_KEY = {k: KEY2JAMO.get(k) for k in KEYS}


def _units(s):
    ko = any('가' <= c <= '힣' for c in s)
    return (decompose(s) if ko else list(s)), ko


def _join(j, ko): return compose(j) if ko else "".join(j)


def _neighbors(ch):
    k = key_of(ch)
    if not k: return []
    x, y = KEYPOS[k]
    return [n for n, (a, b) in KEYPOS.items() if n != k and ((a - x) ** 2 + (b - y) ** 2) ** .5 <= 1.5]


def gen(kind: str, s: str, rng: random.Random):
    j, ko = _units(s)
    if kind == "MODE":
        return hangul_to_qwerty(s) if ko else qwerty_to_hangul(s)
    j = list(j); i = rng.randrange(len(j))
    if kind == "KB":
        nb = _neighbors(j[i])
        if not nb: return None
        k = rng.choice(nb); j[i] = (KEY2JAMO.get(k, k) if ko else k)
    elif kind == "PH":
        part = [b for (a, b) in PHON if a == j[i]]
        if not part: return None
        j[i] = rng.choice(part)
    elif kind == "DEL":
        if len(j) < 3: return None
        del j[i]
    elif kind == "INS":
        k = rng.choice(KEYS); j.insert(i, KEY2JAMO.get(k, k) if ko else k)
    elif kind == "TRANS":
        if len(j) < 2: return None
        i = min(i, len(j) - 2); j[i], j[i + 1] = j[i + 1], j[i]
    elif kind == "RSUB":
        cand = [k for k in KEYS if kbd_sub(j[i], k) == 1.0 and k != j[i]]
        k = rng.choice(cand); j[i] = KEY2JAMO.get(k, k) if ko else k
    return _join(j, ko)


def build_queries(seed=1234, per=2):
    rng, qs = random.Random(seed), []
    for kind in ("KB", "PH", "MODE", "DEL", "INS", "TRANS", "RSUB"):
        for tid, f in FORMS:
            for _ in range(1 if kind == "MODE" else per):
                q = gen(kind, f, rng)
                if q and q != f and q not in ALL and any(c.isalnum() or '가' <= c <= '힣' for c in q): qs.append((kind, q, tid))
    return qs


def acc(pred, qs):
    by = defaultdict(lambda: [0, 0])
    for (k, q, t), p in zip(qs, pred):
        g = "HELD" if k in ("DEL", "INS", "TRANS", "RSUB") else "MODELLED"
        for key in (k, g, "ALL"): by[key][0] += (p == t); by[key][1] += 1
    return {k: round(100 * a / n, 1) for k, (a, n) in by.items()}, by


def timed(fn, qs):
    t0 = time.perf_counter(); out = [fn(q) for _, q, _ in qs]; return out, (time.perf_counter() - t0) / len(qs) * 1000


def run():
    qs = build_queries(); N = len(FORMS); res = {"n_queries": len(qs), "n_forms": N, "by_kind": {k: sum(1 for x in qs if x[0] == k) for k in sorted({x[0] for x in qs})}}
    # --- M0 sweep, M2, M1, M3
    out = {}
    for D in (128, 256, 1024, 4096):
        idx = Index(FORMS, D); p, ms = timed(idx.nearest_ngram, qs); out[f"M0 ngram D={D}"] = (acc(p, qs)[0], ms, N * D)
    for D in (64, 128, 256, 512):                                          # dimension sweep of the jamo-aware vector
        ix = Index(FORMS, D); p, ms = timed(ix.nearest_ngram_jamo, qs); out[f"M0j jamo-ngram D={D}"] = (acc(p, qs)[0], ms, N * D)
    idx = Index(FORMS, 1024)
    p, ms = timed(idx.nearest_ngram_jamo, qs); out["M0j control: ngram over JAMO D=1024"] = (acc(p, qs)[0], ms, N * 1024)
    p, ms = timed(idx.nearest_cad, qs); out["M2 CAD-vector 25d"] = (acc(p, qs)[0], ms, N * 25)
    p1, ms1 = timed(lambda q: resolve_word(q)["best"], qs); out["M1 stage-1 units only"] = (acc(p1, qs)[0], ms1, 0)
    resid = 0
    def m3(q):
        nonlocal resid
        r = resolve_word(q)
        if r["status"] in ("EXACT", "HIGH"): return r["id"]
        resid += 1; return idx.nearest_ngram(q)
    p3, ms3 = timed(m3, qs)
    out["M3 units -> vector(residual)"] = (acc(p3, qs)[0], ms3, int(N * 1024 * resid / len(qs)))
    res["residual_fraction"] = round(100 * resid / len(qs), 1)
    # M5 (EXPLORATORY, not pre-registered): only cheap units (exact U-005, layout-exact U-013) then JAMO vector for the rest
    resid5 = 0
    def m5(q):
        nonlocal resid5
        e = u005(q) or u013(q)
        if e: return e[0][0]
        resid5 += 1; return idx.nearest_ngram_jamo(q)
    p5, ms5 = timed(m5, qs)
    out["M5* cheap units -> JAMO vector (exploratory)"] = (acc(p5, qs)[0], ms5, int(N * 1024 * resid5 / len(qs)))
    res["m5_residual_fraction"] = round(100 * resid5 / len(qs), 1)
    # gated precision/coverage of stage-1
    gated = [(resolve_word(q), t) for _, q, t in qs]
    cov = [x for x in gated if x[0]["status"] in ("EXACT", "HIGH")]
    res["stage1_gate"] = {"coverage_%": round(100 * len(cov) / len(qs), 1), "precision_%": round(100 * sum(r["id"] == t for r, t in cov) / max(1, len(cov)), 1)}
    res["methods"] = {k: {"acc": a, "ms_per_query": round(ms, 3), "dense_vector_ops_per_query": ops} for k, (a, ms, ops) in out.items()}
    # --- vocabulary dimension: unique surface tokens -> unique canonical ids
    surf = {q for _, q, _ in qs}; canon = {resolve_word(q)["id"] for q in surf} - {None}
    res["vocab_dim"] = {"unique_noisy_surfaces": len(surf), "unique_canonical_ids": len(canon), "lexicon_ids": len(LEXICON)}
    # --- sentence-level: fillers + stutter
    rng = random.Random(7); fill = ["음", "그", "어", "아", "저"]; ti = tn = ok = tot = 0
    for _ in range(300):
        a, b = rng.sample(LEXICON, 2); fa, fb = rng.choice(a["forms"]), rng.choice(b["forms"])
        qa = gen("KB", fa, rng) or fa; qb = gen("PH", fb, rng) or fb
        sent = f"{rng.choice(fill)} {rng.choice(fill)} {qa} {qa} {rng.choice(fill)} {qb} {rng.choice(fill)}"
        s = stage1(sent); ti += s["tokens_in"]; tn += s["tokens_kept"]
        ids = [w["id"] for w in s["words"]]; tot += 2; ok += (a["id"] in ids) + (b["id"] in ids)
    res["sentence"] = {"tokens_in": ti, "tokens_after_stage1": tn, "reduction_%": round(100 * (1 - tn / ti), 1), "term_recovery_%": round(100 * ok / tot, 1)}
    # --- negation regression
    neg = [stage1(s) for s in ("안 돼요", "이거 하지 마", "실행 못 해", "음 아니 그게 아니라")]
    res["negation_kept"] = all(r["tags"]["negation"] for r in neg)
    return res


def decide(r: dict) -> dict:
    """Pre-registered criteria (units/ADOPTION_CRITERIA.md). Not edited after seeing results."""
    m0, m3 = r["methods"]["M0 ngram D=1024"], r["methods"]["M3 units -> vector(residual)"]
    c1 = m3["acc"]["HELD"] >= m0["acc"]["HELD"] - 2.0
    gain = m3["acc"]["ALL"] - m0["acc"]["ALL"]; opsred = 100 * (1 - m3["dense_vector_ops_per_query"] / m0["dense_vector_ops_per_query"])
    c2 = gain >= 10 or opsred >= 50
    return {"1_held_not_worse": c1, "2_gain_or_ops": c2, "gain_pp": round(gain, 1), "vector_ops_reduction_%": round(opsred, 1),
            "3_negation_kept": r["negation_kept"], "ADOPT": bool(c1 and c2 and r["negation_kept"])}


if __name__ == "__main__":
    from .registry import check_frozen
    r = run(); r["criteria"] = decide(r); r["frozen_drift"] = check_frozen()
    r["criteria"]["4_frozen_ok"] = not r["frozen_drift"]; r["criteria"]["ADOPT"] = r["criteria"]["ADOPT"] and r["criteria"]["4_frozen_ok"]
    open("units/bench_results.json", "w", encoding="utf-8").write(json.dumps(r, ensure_ascii=False, indent=1))
    print(json.dumps(r, ensure_ascii=False, indent=1))
