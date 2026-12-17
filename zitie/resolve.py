"""Turn what the user typed into items: text, pinyin per character, meaning.

Readings come from two sources. pypinyin reads a run of characters in
context (phrase data), which settles most characters with several readings.
For a word the dictionary knows, the dictionary reading wins where it agrees
with pypinyin apart from tone, because the dictionary marks neutral tones
(朋友 péng you) the way mainland textbooks do. Whatever comes out can be
overridden per item by the user.
"""
from __future__ import annotations

import re
import unicodedata

from . import pinyin as py
from .sheets import is_han

try:                                    # hard dependency in production
    from pypinyin import Style, pinyin as _pypinyin
except ImportError:                     # pragma: no cover
    _pypinyin = None
    Style = None

MAX_WORD = 8
MAX_CHARS = 1500          # per sheet; a guard, not a feature
_SEP = re.compile(r"[\s,，、;；/|。.！!？?：:\"“”‘’'()（）《》<>\[\]【】…—\-]+")
_SKIP_SENSE = re.compile(
    r"^(?:variant of|old variant of|see |see also |abbr\. for|CL:|Taiwan pr\.|"
    r"also pr\.|also written|erhua variant|used in |Kangxi radical|radical |"
    r"Radikal Nr|Radikal \d|ZEW\b|Zähl(?:einheits)?wort)", re.I)
_REDIRECT = re.compile(
    r"(?:erhua variant of|variant of|see also|see|abbr\. for)\s+"
    r"(?:[\u3400-\u9fff]+\|)?([\u3400-\u9fff]+)", re.I)
_PAREN = re.compile(r"\s*\([^()]*\)")
_NAME_TAGS = {"Eig", "Fam", "Vorn"}

# The handful of function words where a dictionary gloss helps a learner least.
# Keyed by word and marked reading; (German, English).
_CURATED = {
    ("的", "de"): ("Partikel: Besitz, Attribut", "particle: possession, attribute"),
    ("了", "le"): ("Partikel: abgeschlossen, neu", "particle: completed, changed"),
    ("着", "zhe"): ("Partikel: dauert an", "particle: ongoing"),
    ("得", "de"): ("Partikel: Grad, Ergebnis", "particle: degree, result"),
    ("得", "děi"): ("müssen", "must, have to"),
    ("得", "dé"): ("bekommen, erhalten", "to get, to obtain"),
    ("地", "de"): ("Partikel: bildet Adverb", "particle: forms adverbs"),
    ("过", "guo"): ("Partikel: schon einmal", "particle: ever, before"),
    ("吗", "ma"): ("Fragepartikel", "question particle"),
    ("呢", "ne"): ("Partikel: und …?", "particle: and …?"),
    ("吧", "ba"): ("Partikel: Vorschlag", "particle: suggestion"),
    ("啊", "a"): ("Partikel: Ausruf", "particle: exclamation"),
    ("们", "men"): ("Mehrzahl (Personen)", "plural (people)"),
    ("个", "gè"): ("Zählwort (allgemein)", "measure word (general)"),
    ("个", "ge"): ("Zählwort (allgemein)", "measure word (general)"),
    ("是", "shì"): ("sein; ja, richtig", ""),
    ("和", "hé"): ("und, mit", "and, with"),
    ("在", "zài"): ("in, an, bei; sich befinden", ""),
    ("有", "yǒu"): ("haben; es gibt", "to have; there is"),
    ("不", "bù"): ("nicht, nein", "not, no"),
    ("也", "yě"): ("auch", ""),
    ("都", "dōu"): ("alle, beide", ""),
    ("很", "hěn"): ("sehr", ""),
    ("这", "zhè"): ("dies, diese", "this, these"),
    ("那", "nà"): ("das dort, jene", "that, those"),
    ("他", "tā"): ("er", "he"),
    ("你们", "nǐ men"): ("ihr", "you (plural)"),
    ("我们", "wǒ men"): ("wir", ""),
    ("他们", "tā men"): ("sie (Mehrzahl)", "they"),
    ("她们", "tā men"): ("sie (Mehrzahl, weiblich)", "they (female)"),
    ("什么", "shén me"): ("was", ""),
    ("长", "cháng"): ("lang", ""),
    ("长", "zhǎng"): ("wachsen; Leiter, Chef", "to grow; chief"),
    ("行", "xíng"): ("gehen; in Ordnung", "to go; all right"),
    ("行", "háng"): ("Reihe; Branche", "row; line of business"),
    ("书", "shū"): ("Buch; schreiben", ""),
    ("过", "guò"): ("vorbeigehen, überqueren; verbringen", ""),
}


def han_runs(text: str) -> list[str]:
    """Runs of Chinese characters, in order; everything else separates."""
    out: list[str] = []
    cur = ""
    for ch in text:
        if is_han(ch):
            cur += ch
        elif cur:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def tokens(text: str) -> list[str]:
    """What the user separated: words as typed, without punctuation."""
    out: list[str] = []
    for part in _SEP.split(unicodedata.normalize("NFC", text)):
        for run in han_runs(part):
            out.append(run)
    return out


def unique_chars(text: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for ch in text:
        if is_han(ch) and ch not in seen:
            seen.add(ch)
            out.append(ch)
    return out


def segment(run: str, store) -> list[str]:
    """Longest dictionary match from the left; unknown characters stand alone."""
    out: list[str] = []
    i = 0
    n = len(run)
    while i < n:
        for L in range(min(MAX_WORD, n - i), 1, -1):
            if store.has_word(run[i:i + L]):
                out.append(run[i:i + L])
                i += L
                break
        else:
            out.append(run[i])
            i += 1
    return out


def _context_reading(run: str) -> list[str]:
    """One marked syllable per character of a run of Han characters."""
    if _pypinyin is None or not run:
        return [""] * len(run)
    got = _pypinyin(run, style=Style.TONE, heteronym=False, errors=lambda s: [""] * len(s))
    syl = [g[0] if g else "" for g in got]
    if len(syl) != len(run):                       # never trust alignment blindly
        syl = []
        for ch in run:
            g = _pypinyin(ch, style=Style.TONE, heteronym=False, errors=lambda s: [""])
            syl.append(g[0][0] if g and g[0] else "")
    return [unicodedata.normalize("NFC", s) for s in syl]


def char_readings(ch: str, store) -> list[str]:
    """Every reading known for a character, likeliest first."""
    out: list[str] = []
    if _pypinyin is not None:
        got = _pypinyin(ch, style=Style.TONE, heteronym=True, errors=lambda s: [[]])
        if got and got[0]:
            out.extend(unicodedata.normalize("NFC", s) for s in got[0] if s)
    h = store.hanzi(ch)
    if h:
        for p in h["pinyin"]:
            if p not in out:
                out.append(p)
    seen: set[str] = set()
    return [p for p in out if not (p in seen or seen.add(p))]


def _dict_syllables(entry_pinyin: str) -> list[str]:
    return [py.syllable_to_marks(s).lower() if not s[:1].isupper() else py.syllable_to_marks(s)
            for s in entry_pinyin.split()]


def word_reading(word: str, context: list[str], store) -> tuple[list[str], dict | None]:
    """Reading of a dictionary word, and the entry it came from.

    Among the dictionary's readings, the one that matches the context reading
    apart from tone is taken; of several such, the one with a neutral tone.
    """
    entries = store.word(word)
    if not entries:
        return context, None
    ctx_plain = [py.strip_tones(s).lower() for s in context]
    scored = []
    for pos, e in enumerate(entries):
        syl = _dict_syllables(e["pinyin"])
        if len(syl) != len(word):
            continue
        plain = [py.strip_tones(s).lower() for s in syl]
        proper = e["pinyin"][:1].isupper()
        same = plain == ctx_plain
        neutral = any(py.tone_of(s) == 5 for s in syl)
        # ordinary words before names; agreement with context; neutral tone; file order
        scored.append((proper, not same, not neutral, pos, syl, e))
    if not scored:
        return context, entries[0]
    scored.sort(key=lambda t: t[:4])
    best = scored[0]
    return [s.lower() for s in best[4]], best[5]


def _entry_for(entries, syllables: list[str]):
    want = [s.lower() for s in syllables]
    for e in entries:
        if [s.lower() for s in _dict_syllables(e["pinyin"])] == want:
            return e
    return None


def _sense(raw: str, lang: str, alts_kept: int = 2) -> tuple[str, bool, str]:
    """(cleaned sense, is it a proper name, text of a purely bracketed sense)."""
    raw = raw.strip()
    if _SKIP_SENSE.match(raw):
        return "", False, ""
    s = re.sub(r"\s*\[[^\]]*\]", "", raw)                       # pinyin in brackets
    s = re.sub(r"[\u3400-\u9fff]+(?:\|[\u3400-\u9fff]+)?", "", s)   # Chinese cross-references
    groups = re.findall(r"\(([^()]*)\)", s)
    name = any(t.strip() in _NAME_TAGS for g in groups for t in g.split(","))
    name = name or raw.lower().startswith("surname ")
    core = _PAREN.sub("", s)
    core = re.sub(r"\s+([,;:!?])", r"\1", core)
    core = re.sub(r"\s{2,}", " ", core).strip(" ;,:")
    if lang == "de" and core:
        alts = [a.strip(" :") for a in re.split(r"[,;]\s*", core)]
        alts = [a for a in alts if a and not a.startswith("ZEW")]
        core = ", ".join(alts[:alts_kept])
    inner = groups[0].strip() if groups and not core else ""
    return core, name, inner


def _clip(s: str, limit: int) -> str:
    if len(s) <= limit:
        return s
    cut = s[:limit - 1]
    if " " in cut[limit // 2:]:
        cut = cut[:cut.rindex(" ")]
    return cut.rstrip(" ,;:") + "…"


def _gloss(raw: str, lang: str, limit: int) -> tuple[str, int]:
    """(gloss, rank): 0 ordinary senses, 1 only names, 2 only a bracketed remark."""
    if not raw:
        return "", 9
    plain: list[str] = []
    names: list[str] = []
    inner: list[str] = []
    parts = [p for p in raw.split("/") if p.strip()]
    for part in parts:
        core, name, bracket = _sense(part, lang, 3 if len(parts) == 1 else 2)
        if core:
            target = names if name else plain
            if core.lower() not in (x.lower() for x in target):
                target.append(core)
        elif bracket and len(bracket) > 3:
            inner.append(bracket)
    rank = 0 if plain else 1 if names else 2 if inner else 9
    senses = plain or names or inner
    out = ""
    for s in senses[:3]:
        cand = s if not out else out + "; " + s
        if len(cand) > limit:
            break
        out = cand
    if not out and senses:
        out = _clip(senses[0], limit)
    return out, rank


def short_gloss(raw: str, lang: str = "en", limit: int = 64) -> str:
    """The first senses of a dictionary gloss, cleaned for one narrow line.

    Part-of-speech tags and bracketed remarks go; names (surnames, places) are
    used only when the entry has nothing else.
    """
    return _gloss(raw, lang, limit)[0]


def _candidates(word: str, syllables: list[str], entry: dict | None, lg: str, store,
                tier: int) -> list[str]:
    """Raw glosses. Tier 0: entries with this reading. Tier 1: everything else."""
    entries = store.word(word)
    want = [s.lower() for s in syllables]
    same = [e for e in entries
            if want and [s.lower() for s in _dict_syllables(e["pinyin"])] == want]
    if entry is not None and entry not in same:
        same.append(entry)
    out: list[str] = []
    if tier == 0:
        # ordinary entries first, names with the same reading after them
        for e in sorted(same, key=lambda e: e["pinyin"][:1].isupper()):
            if e.get(lg):
                out.append(e[lg])
        return out
    if len(word) == 1:
        h = store.hanzi(word)
        if h and h.get(lg):
            out.append(h[lg])
    for e in entries:
        if e not in same and e.get(lg):
            out.append(e[lg])
    return out


def meaning(word: str, syllables: list[str], entry: dict | None, lang: str, store,
            limit: int = 64, _depth: int = 0) -> tuple[str, str]:
    """(gloss, language it is in).

    Order of preference: a real sense in the wanted language, a real sense in
    English, then a bracketed remark. Entries with the item's reading come
    before entries with another reading.
    """
    if not lang:
        return "", ""
    cur = _CURATED.get((word, " ".join(syllables).lower()))
    if cur:
        g = cur[0] if lang == "de" else cur[1]
        if g:
            return g, lang
    langs = [lang] + (["en"] if lang != "en" else [])
    for tier in (0, 1):
        best = None
        raw_seen: list[str] = []
        for li, lg in enumerate(langs):
            for c in _candidates(word, syllables, entry, lg, store, tier):
                raw_seen.append(c)
                g, rank = _gloss(c, lg, limit)
                if g:
                    score = (rank >= 2, li, rank)
                    if best is None or score < best[0]:
                        best = (score, g, lg)
        if best:
            return best[1], best[2]
        if _depth == 0:                       # "erhua variant of …", "see …"
            for c in raw_seen:
                m = _REDIRECT.search(c)
                if m and m.group(1) != word:
                    g, glang = meaning(m.group(1), [], None, lang, store, limit, 1)
                    if g:
                        return g, glang
    return "", ""


def _apply_override(item: dict, over: dict | None):
    if not over:
        return
    o = over.get(item["t"])
    if not isinstance(o, dict):
        return
    p = o.get("p")
    if isinstance(p, str) and p.strip():
        syl = py.split_syllables(py.normalise_user(p))
        n = len(item["t"])
        if len(syl) == n:
            item["p"] = syl
        elif n == 1:
            item["p"] = ["".join(syl)]
        else:                                  # wrong count: keep it readable anyway
            item["p"] = (syl + [""] * n)[:n]
        item["edited"] = True
    if isinstance(o.get("m"), str):
        item["m"] = o["m"].strip()[:120]
        item["mlang"] = ""
        item["edited"] = True


_AFFIX = set("们的了儿子着过吗呢吧啊")


def make_item(word: str, context: list[str], lang: str, over, store) -> dict:
    if len(word) == 1:
        syl = context if context and context[0] else (char_readings(word, store)[:1] or [""])
        entry = _entry_for(store.word(word), syl)
        m, mlang = meaning(word, syl, entry, lang, store)
    elif store.has_word(word):
        syl, entry = word_reading(word, context, store)
        m, mlang = meaning(word, syl, entry, lang, store)
    else:
        # not a dictionary word (朋友们): read it piece by piece, and borrow the
        # meaning when it is one word plus an ending
        syl, m, mlang, i = [], "", "", 0
        pieces = segment(word, store)
        for w in pieces:
            c = context[i:i + len(w)]
            i += len(w)
            if len(w) == 1:
                syl.extend(c if c and c[0] else (char_readings(w, store)[:1] or [""]))
            else:
                syl.extend(word_reading(w, c, store)[0])
        stems = [w for w in pieces if not (len(w) == 1 and w in _AFFIX)]
        if len(stems) == 1 and len(stems[0]) > 1:
            j = word.index(stems[0])
            m, mlang = meaning(stems[0], syl[j:j + len(stems[0])], None, lang, store)
    item = {"t": word, "p": list(syl), "m": m, "mlang": mlang}
    _apply_override(item, over)
    return item


def alternatives(word: str, store) -> list[str]:
    """Other readings to offer for an item."""
    out: list[str] = []
    if len(word) == 1:
        out = char_readings(word, store)
    else:
        for e in store.word(word):
            syl = _dict_syllables(e["pinyin"])
            if len(syl) == len(word):
                s = " ".join(x.lower() for x in syl)
                if s not in out:
                    out.append(s)
        ctx = " ".join(_context_reading(word))
        if ctx.strip() and ctx not in out:
            out.append(ctx)
    return out[:6]


def items_for(text: str, mode: str, unit: str, lang: str, over, store) -> list[dict]:
    """Items for every mode except 'text'."""
    text = text[:MAX_CHARS * 2]
    out: list[dict] = []
    seen: set[str] = set()
    count = 0
    for tok in tokens(text):
        ctx = _context_reading(tok)
        if mode == "strokes" or unit == "char":
            parts = [(ch, [ctx[i]]) for i, ch in enumerate(tok)]
        else:
            parts = []
            i = 0
            # a token the dictionary knows stays whole; otherwise cut it into words
            pieces = [tok] if (store.has_word(tok) or len(tok) <= 4) else segment(tok, store)
            for w in pieces:
                parts.append((w, ctx[i:i + len(w)]))
                i += len(w)
        for w, c in parts:
            if w in seen:
                continue
            seen.add(w)
            count += len(w)
            if count > MAX_CHARS:
                return out
            out.append(make_item(w, c, lang, over, store))
    return out


def lines_for(text: str, lang: str, over, store) -> list[list[dict]]:
    """Mode 'text': every input line becomes a list of items, punctuation kept."""
    out: list[list[dict]] = []
    count = 0
    for raw in unicodedata.normalize("NFC", text).splitlines():
        raw = raw.strip()
        if not raw:
            continue
        line: list[dict] = []
        run = ""

        def flush():
            nonlocal run, count
            if not run:
                return
            ctx = _context_reading(run)
            i = 0
            for w in segment(run, store):
                item = make_item(w, ctx[i:i + len(w)], "", over, store)
                line.append(item)
                i += len(w)
            count += len(run)
            run = ""

        for ch in raw:
            if is_han(ch):
                run += ch
            else:
                flush()
                if not ch.isspace():
                    line.append({"t": ch, "p": [""], "m": "", "punct": True})
                    count += 1
        flush()
        if line:
            out.append(line)
        if count > MAX_CHARS:
            break
    return out


def describe(items: list[dict], store) -> list[dict]:
    """Items as the editor on the phone shows them."""
    out = []
    for it in items:
        if it.get("punct"):
            continue
        missing = [ch for ch in it["t"] if store.get(ch) is None]
        out.append({
            "t": it["t"], "p": " ".join(s for s in it["p"] if s), "m": it["m"],
            "mlang": it.get("mlang", ""), "edited": bool(it.get("edited")),
            "alts": alternatives(it["t"], store),
            "missing": missing,
            "noorder": [ch for ch in it["t"] if store.get(ch) is not None
                        and store.n_strokes(ch) == 0],
        })
    return out
