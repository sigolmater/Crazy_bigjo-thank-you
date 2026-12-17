"""Stage-1 units U-001..U-012. Each is one routine; none uses randomness or learned weights."""
from __future__ import annotations
import re, unicodedata
from .registry import unit
from .hangul import decompose, qwerty_to_hangul, hangul_to_qwerty, KEY2JAMO, JAMO2KEY
from .lexicon import FORM2ID, FORM2ID_CF, LEXICON

# ---------- shared cost tables (pure data) --------------------------------------------------
_ROWS = [("qwertyuiop", 0.0), ("asdfghjkl", 0.25), ("zxcvbnm", 0.75)]
KEYPOS = {ch: (i + off, r) for r, (row, off) in enumerate(_ROWS) for i, ch in enumerate(row)}


def key_of(ch: str):
    k = JAMO2KEY.get(ch, ch)
    k = k.lower()
    return k if k in KEYPOS else None


def kbd_sub(a: str, b: str) -> float:
    ka, kb = key_of(a), key_of(b)
    if not ka or not kb: return 1.0
    if ka == kb: return 0.15                                   # same key (shift variant)
    (x1, y1), (x2, y2) = KEYPOS[ka], KEYPOS[kb]
    return 0.35 if ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** .5 <= 1.5 else 1.0


_PH = [(("ㄱ","ㄲ","ㅋ"), .3), (("ㄷ","ㄸ","ㅌ"), .3), (("ㅂ","ㅃ","ㅍ"), .3), (("ㅈ","ㅉ","ㅊ"), .3), (("ㅅ","ㅆ"), .3),
       (("ㅐ","ㅔ"), .2), (("ㅒ","ㅖ"), .2), (("ㅚ","ㅙ","ㅞ","ㅐ","ㅔ"), .35), (("ㅢ","ㅣ","ㅔ"), .35),
       (("ㅓ","ㅗ"), .5), (("ㅡ","ㅜ"), .5), (("ㄴ","ㅇ","ㅁ"), .5), (("ㄹ","ㄴ"), .5)]
PHON = {}
for grp, c in _PH:
    for a in grp:
        for b in grp:
            if a != b: PHON[(a, b)] = min(c, PHON.get((a, b), 9))


def phon_sub(a: str, b: str) -> float:
    return PHON.get((a, b), 1.0)


def edit_sub(a: str, b: str) -> float:
    return 1.0


def wdist(a: list[str], b: list[str], sub, trans: float | None = None) -> float:
    """Weighted Levenshtein (+ adjacent transposition if `trans` is given). ins/del cost 1."""
    n, m = len(a), len(b)
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1): d[i][0] = float(i)
    for j in range(1, m + 1): d[0][j] = float(j)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = 0.0 if a[i - 1] == b[j - 1] else sub(a[i - 1], b[j - 1])
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c)
            if trans is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + trans)
    return d[n][m]


def _j(s: str) -> list[str]:
    return decompose(s) if any('가' <= c <= '힣' for c in s) else list(s.lower()) if s.isascii() else decompose(s)


def has_hangul(w: str) -> bool:
    """Syllables (가-힣) OR bare jamo (ㄱ-ㅣ), which is what a wrong-layout English word becomes."""
    return any('가' <= c <= '힣' or 'ㄱ' <= c <= 'ㅣ' for c in w)


# ---------- text cleanup units ----------------------------------------------------------------
FILLERS = {"어", "음", "아", "그", "저", "뭐", "막", "에", "으", "흠", "uh", "um", "er", "like"}
NEGATION = {"아니", "안", "못", "말고", "마", "말아", "없", "no", "not", "don't", "never"}
PARTICLES = ["에서", "으로", "이다", "하고", "에게", "까지", "부터", "이", "가", "은", "는", "을", "를", "에", "로", "도", "의", "과", "와", "만"]


@unit("U-001", "normalize", "text", "text", "NFC, 공백 정리, 전각→반각")
def u001(t: str, **_):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", t)).strip()


@unit("U-002", "filler-drop", "text", "tokens", "독립 군말 토큰 제거(부정어는 보존)")
def u002(t: str, **_):
    toks = t.split(" ")
    return [w for w in toks if w.lower().strip(",.?!") not in FILLERS or w in NEGATION]


@unit("U-003", "stutter-collapse", "tokens", "tokens", "연속 반복 토큰을 하나로")
def u003(toks: list[str], **_):
    out = []
    for w in toks:
        if not out or out[-1] != w: out.append(w)
    return out


@unit("U-004", "particle-split", "tokens", "stems", "조사 분리: [(어간, 조사)]")
def u004(toks: list[str], **_):
    out = []
    for w in toks:
        if w in FORM2ID or not any('가' <= c <= '힣' for c in w):
            out.append((w, "")); continue
        for p in PARTICLES:
            if w.endswith(p) and len(w) > len(p):
                out.append((w[:-len(p)], p)); break
        else:
            out.append((w, ""))
    return out


# ---------- recognition units (each returns candidates [(term_id, dist, unit_id, form)]) -----------
_LEXJ = [(t["id"], [(f, _j(f)) for f in t["forms"]]) for t in LEXICON]   # jamo of every form computed ONCE


def _cands(word: str, sub, trans, uid: str, k=3):
    wj, res = _j(word), []
    for tid, forms in _LEXJ:
        best = min((wdist(wj, fj, sub, trans), f) for f, fj in forms)
        res.append((tid, best[0], uid, best[1]))
    return sorted(res, key=lambda r: r[1])[:k]


@unit("U-005", "lexicon-exact", "word", "cands", "사전 정확 일치 → 정규 번호")
def u005(word: str, **_):
    return [(FORM2ID_CF[word.casefold()], 0.0, "U-005", word)] if word.casefold() in FORM2ID_CF else []


@unit("U-006", "phonetic", "word", "cands", "발음 유사(된소리·거센소리·ㅐ/ㅔ·받침 등) 가중 편집거리")
def u006(word: str, **_): return _cands(word, phon_sub, None, "U-006")


@unit("U-007", "keyboard-adjacent", "word", "cands", "두벌식/QWERTY 인접 키 오타 가중 편집거리")
def u007(word: str, **_): return _cands(word, kbd_sub, None, "U-007")


@unit("U-008", "edit-generic", "word", "cands", "삭제·삽입·치환·전치(Damerau) 일반 편집거리")
def u008(word: str, **_): return _cands(word, edit_sub, 0.7, "U-008")


@unit("U-009", "layout-mismatch", "word", "cands", "한영 전환 누락: 영문키로 친 한글/한글키로 친 영문 복원 후 사전 대조")
def u009(word: str, **_):
    if word.isascii() and word.isalpha(): alt = qwerty_to_hangul(word)
    elif has_hangul(word): alt = hangul_to_qwerty(word)
    else: return []
    if alt == word: return []
    out = [(FORM2ID_CF[alt.casefold()], 0.0, "U-009", alt)] if alt.casefold() in FORM2ID_CF else []
    if out: return out
    return [(t, d + 0.25, "U-009", f) for t, d, _, f in _cands(alt, edit_sub, 0.7, "U-009", 1)]


@unit("U-010", "nuance-tags", "tokens", "tags", "의문·부정·공손·완곡 단서를 태그로 추출(삭제 아님)")
def u010(toks: list[str], **_):
    s = " ".join(toks)
    return {"negation": any(w in NEGATION or w.startswith(("안 ", "못 ")) for w in toks) or bool(re.search(r"(지 마|하지 않|않[는다아]|없)", s)),
            "question": bool(re.search(r"[?？]|(까|니|나요|냐)$", s)),
            "polite": bool(re.search(r"(요|습니다|세요|십시오)$", s)),
            "hedge": any(w in {"좀", "약간", "혹시", "아마", "maybe", "perhaps"} for w in toks)}


@unit("U-011", "fusion", "cands_list", "resolved", "후보 융합: 최소거리 단위 채택 + 모호성 검사")
def u011(lists, **_):
    best = {}
    for c in (x for l in lists for x in l):
        if c[0] not in best or c[1] < best[c[0]][1]: best[c[0]] = c
    rk = sorted(best.values(), key=lambda r: r[1])
    if not rk: return {"id": None, "score": 0.0, "by": None, "status": "UNRESOLVED"}
    t, d, u, f = rk[0]
    ln = max(len(_j(f)), 1); score = max(0.0, 1 - d / ln)
    margin = (rk[1][1] - d) / ln if len(rk) > 1 else 1.0
    status = "EXACT" if d == 0 else "HIGH" if score >= .8 and margin >= .08 else "MID" if score >= .6 else "UNRESOLVED"
    return {"id": t if status != "UNRESOLVED" else None, "score": round(score, 3), "margin": round(margin, 3), "by": u, "status": status, "best": t}


@unit("U-013", "layout-exact", "word", "cands", "한영 전환 복원 후 사전 정확 일치만(O(1), 편집거리 없음) — 값싼 유닛")
def u013(word: str, **_):
    if word.isascii() and word.isalpha(): alt = qwerty_to_hangul(word)
    elif has_hangul(word): alt = hangul_to_qwerty(word)
    else: return []
    return [(FORM2ID_CF[alt.casefold()], 0.0, "U-013", alt)] if alt != word and alt.casefold() in FORM2ID_CF else []


def resolve_word(word: str) -> dict:
    """Standard assembly for one word: exact -> (layout, phonetic, keyboard, edit) -> fusion."""
    exact = u005(word)
    if exact: return u011([exact])
    return u011([u009(word), u006(word), u007(word), u008(word)])


@unit("U-012", "stage1-sentence", "text", "stage1", "문장 1차 분리: 정규화→군말·반복 제거→조사 분리→단어 해소→뉘앙스 태그")
def u012(text: str, **_):
    toks = u003(u002(u001(text)))
    stems = u004(toks)
    words = [{"surface": s, "particle": p, **resolve_word(s)} for s, p in stems]
    return {"tokens_in": len(u001(text).split(" ")), "tokens_kept": len(toks), "words": words,
            "tags": u010(toks), "resolved": sum(w["status"] in ("EXACT", "HIGH") for w in words)}
