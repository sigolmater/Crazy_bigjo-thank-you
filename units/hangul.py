"""Hangul <-> 두벌식 keyboard keys. Deterministic, stdlib only."""
from __future__ import annotations
# compatibility-jamo tables (self-contained: units must not depend on higher layers such as petmirror)
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"

_CONS = {'r':'ㄱ','R':'ㄲ','s':'ㄴ','e':'ㄷ','E':'ㄸ','f':'ㄹ','a':'ㅁ','q':'ㅂ','Q':'ㅃ','t':'ㅅ','T':'ㅆ',
         'd':'ㅇ','w':'ㅈ','W':'ㅉ','c':'ㅊ','z':'ㅋ','x':'ㅌ','v':'ㅍ','g':'ㅎ'}
_VOW = {'k':'ㅏ','o':'ㅐ','i':'ㅑ','O':'ㅒ','j':'ㅓ','p':'ㅔ','u':'ㅕ','P':'ㅖ','h':'ㅗ','y':'ㅛ','n':'ㅜ','b':'ㅠ','m':'ㅡ','l':'ㅣ'}
KEY2JAMO = {**_CONS, **_VOW}
JAMO2KEY = {v: k for k, v in KEY2JAMO.items()}
CONSONANTS, VOWELS = set(_CONS.values()), set(_VOW.values()) | set("ㅘㅙㅚㅝㅞㅟㅢ")
V2 = {('ㅗ','ㅏ'):'ㅘ', ('ㅗ','ㅐ'):'ㅙ', ('ㅗ','ㅣ'):'ㅚ', ('ㅜ','ㅓ'):'ㅝ', ('ㅜ','ㅔ'):'ㅞ', ('ㅜ','ㅣ'):'ㅟ', ('ㅡ','ㅣ'):'ㅢ'}
J2 = {('ㄱ','ㅅ'):'ㄳ', ('ㄴ','ㅈ'):'ㄵ', ('ㄴ','ㅎ'):'ㄶ', ('ㄹ','ㄱ'):'ㄺ', ('ㄹ','ㅁ'):'ㄻ', ('ㄹ','ㅂ'):'ㄼ',
      ('ㄹ','ㅅ'):'ㄽ', ('ㄹ','ㅌ'):'ㄾ', ('ㄹ','ㅍ'):'ㄿ', ('ㄹ','ㅎ'):'ㅀ', ('ㅂ','ㅅ'):'ㅄ'}
_V2_INV, _J2_INV = {v: k for k, v in V2.items()}, {v: k for k, v in J2.items()}
_JONG_SET = set(_JONG[1:])


def _syll(cho, jung, jong):
    return chr(0xAC00 + (_CHO.index(cho) * 21 + _JUNG.index(jung)) * 28 + (_JONG.index(jong) if jong else 0))


def compose(jamos: list[str]) -> str:
    out, i, n = [], 0, len(jamos)
    isv = lambda k: k < n and jamos[k] in VOWELS
    while i < n:
        c = jamos[i]
        if c in CONSONANTS and c in _CHO and isv(i + 1):
            cho, jung, i = c, jamos[i + 1], i + 2
            if i < n and (jung, jamos[i]) in V2:
                jung, i = V2[(jung, jamos[i])], i + 1
            jong = None
            if i < n and jamos[i] in CONSONANTS and jamos[i] in _JONG_SET and not isv(i + 1):
                jong, i = jamos[i], i + 1
                if i < n and (jong, jamos[i]) in J2 and not isv(i + 1):
                    jong, i = J2[(jong, jamos[i])], i + 1
            out.append(_syll(cho, jung, jong))
        else:
            out.append(c); i += 1
    return "".join(out)


def decompose(s: str) -> list[str]:
    out = []
    for ch in s:
        o = ord(ch) - 0xAC00
        if 0 <= o < 11172:
            out.append(_CHO[o // 588])
            v = _JUNG[(o % 588) // 28]; out.extend(_V2_INV.get(v, (v,)))
            if o % 28:
                j = _JONG[o % 28]; out.extend(_J2_INV.get(j, (j,)))
        else:
            out.append(ch)
    return out


def qwerty_to_hangul(s: str) -> str:
    return compose([KEY2JAMO.get(ch) or KEY2JAMO.get(ch.lower()) or ch for ch in s])


def hangul_to_qwerty(s: str) -> str:
    return "".join(JAMO2KEY.get(j, j) for j in decompose(s))
