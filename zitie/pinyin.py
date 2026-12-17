"""Pinyin helpers: numbered <-> tone-mark conversion and normalisation.

Dictionaries (CC-CEDICT, HanDeDict) write "lu:4" or "nv3"; a sheet shows "lǜ"
and "nǚ". Users may type either form when they correct a reading.
"""
from __future__ import annotations

import re
import unicodedata

_MARK = {1: "̄", 2: "́", 3: "̌", 4: "̀"}
_MARK_TO_TONE = {v: k for k, v in _MARK.items()}
_VOWELS = "aeiouüAEIOUÜ"
_SYL = re.compile(r"^([A-Za-zÜüêÊ:]+?)([0-5])?$")


def _normalise_u(s: str) -> str:
    return (s.replace("u:", "ü").replace("U:", "Ü")
             .replace("v", "ü").replace("V", "Ü"))


def syllable_to_marks(syl: str) -> str:
    """'guo4' -> 'guò', 'lu:4' -> 'lǜ', 'r5' -> 'r', 'ma5' -> 'ma'.

    Anything that is not a numbered syllable comes back unchanged.
    """
    syl = syl.strip()
    m = _SYL.match(_normalise_u(syl))
    if not m:
        return syl
    body, tone = m.group(1), int(m.group(2) or 0)
    if tone not in _MARK:
        return unicodedata.normalize("NFC", body)
    low = body.lower()
    if "a" in low:
        i = low.index("a")
    elif "e" in low:
        i = low.index("e")
    elif "ou" in low:
        i = low.index("o")
    else:
        idx = [k for k, ch in enumerate(body) if ch in _VOWELS]
        if idx:
            i = idx[-1]
        else:
            # syllabic nasals: ń ň ǹ, ḿ; "ng" carries it on the n
            idx = [k for k, ch in enumerate(low) if ch in "nm"]
            if not idx:
                return body
            i = idx[0]
    out = body[: i + 1] + _MARK[tone] + body[i + 1:]
    return unicodedata.normalize("NFC", out)


def to_marks(text: str) -> str:
    """Convert every numbered syllable in a string; keep the rest.

    'Bei3 jing1' -> 'Běi jīng'; already marked text passes through.
    """
    return " ".join(syllable_to_marks(p) for p in text.split())


def split_syllables(text: str) -> list[str]:
    return [p for p in re.split(r"[\s·]+", text.strip()) if p]


def strip_tones(text: str) -> str:
    """'lǜ sè' -> 'lü se': the tone marks go, the ü stays (lù and lǜ are different)."""
    d = unicodedata.normalize("NFD", text)
    d = "".join(ch for ch in d if ch not in "\u0304\u0301\u030c\u0300")
    return unicodedata.normalize("NFC", d)


def tone_of(syl: str) -> int:
    """Tone number of a marked or numbered syllable; 5 for neutral."""
    syl = syl.strip()
    if syl[-1:].isdigit():
        t = int(syl[-1])
        return t if 1 <= t <= 4 else 5
    for ch in unicodedata.normalize("NFD", syl):
        if ch in _MARK_TO_TONE:
            return _MARK_TO_TONE[ch]
    return 5


def normalise_user(text: str) -> str:
    """What a user typed as pinyin, in display form."""
    text = unicodedata.normalize("NFC", text.strip())
    if re.search(r"[1-5]", text):
        text = to_marks(text)
    return re.sub(r"\s+", " ", text)
