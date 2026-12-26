"""Hangul jamo decomposition so STT near-misses compare by sound, not by syllable."""
from difflib import SequenceMatcher

_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"


def to_jamo(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch) - 0xAC00
        if 0 <= o < 11172:
            out.append(_CHO[o // 588])
            out.append(_JUNG[(o % 588) // 28])
            if o % 28:
                out.append(_JONG[o % 28])
        else:
            out.append(ch.lower())
    return "".join(out)


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, to_jamo(a), to_jamo(b)).ratio()
