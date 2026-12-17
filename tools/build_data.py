#!/usr/bin/env python3
"""Build data/zitie.sqlite, the Latin font and the logo from vendor-data/.

Run from the project folder, isolated from the data it reads:

    .venv/bin/python -I tools/build_data.py

Inputs are fetched by tools/fetch_data.sh. Needs fontTools (build time only).
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sqlite3
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)                      # our own package only

from zitie import pinyin as py                # noqa: E402

V = os.path.join(ROOT, "vendor-data")
OUT = os.path.join(ROOT, "data", "zitie.sqlite")
FONTS = os.path.join(ROOT, "zitie", "fonts")
WEB = os.path.join(ROOT, "web")

MAX_WORD = 8
GLOSS_MAX = 260

PUNCT_RANGES = [(0x3000, 0x303F), (0xFF00, 0xFF65), (0xFFE0, 0xFFE6),
                (0x2010, 0x2027), (0x2030, 0x203B), (0x00B7, 0x00B7)]


def is_han(cp: int) -> bool:
    return (0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or 0x20000 <= cp <= 0x2FA1F
            or 0xF900 <= cp <= 0xFAFF or cp == 0x3007)


def json_lines(name: str):
    path = os.path.join(V, name)
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def pack(obj) -> bytes:
    return zlib.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)


# ------------------------------------------------------------------ glyphs

def load_graphics():
    """char -> (strokes, starts, source). animCJK first, Hanzi Writer fills gaps."""
    out: dict[str, tuple] = {}
    counts = {}
    for name, tag in (("graphicsZhHans.txt", "animcjk-hans"), ("graphicsZhHant.txt", "animcjk-hant")):
        n = 0
        for e in json_lines(name):
            ch = e["character"]
            if ch in out or len(ch) != 1 or not e.get("strokes"):
                continue
            starts = [m[0] for m in e.get("medians", []) if m]
            if len(starts) != len(e["strokes"]):
                starts = []
            out[ch] = (e["strokes"], starts, tag)
            n += 1
        counts[tag] = n
    with open(os.path.join(V, "hanzi-writer-all.json"), encoding="utf-8") as f:
        hw = json.load(f)
    n = 0
    for ch, e in hw.items():
        if ch in out or len(ch) != 1 or not e.get("strokes"):
            continue
        starts = [m[0] for m in e.get("medians", []) if m]
        if len(starts) != len(e["strokes"]):
            starts = []
        out[ch] = (e["strokes"], starts, "hanzi-writer")
        n += 1
    counts["hanzi-writer"] = n
    return out, hw, counts


def radical_strokes(ch: str, strokes, starts, hw) -> list[int]:
    """Radical stroke indices from Hanzi Writer, only where the order agrees."""
    e = hw.get(ch)
    if not e or not e.get("radStrokes") or len(e["strokes"]) != len(strokes) or not starts:
        return []
    for i, m in enumerate(e.get("medians", [])):
        if not m or i >= len(starts):
            return []
        dx, dy = m[0][0] - starts[i][0], m[0][1] - starts[i][1]
        if dx * dx + dy * dy > 70 * 70:
            return []
    return [int(i) for i in e["radStrokes"] if 0 <= int(i) < len(strokes)]


def font_outlines(have: set[str]):
    """Whole-glyph outlines from AR PL UKai for what has no stroke data."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(os.path.join(V, "ukai.ttc"), fontNumber=0, lazy=True)
    upm = font["head"].unitsPerEm
    scale = 1024.0 / upm
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"]
    out = {}
    for cp, gname in cmap.items():
        ch = chr(cp)
        if ch in have:
            continue
        punct = any(a <= cp <= b for a, b in PUNCT_RANGES)
        if not (punct or is_han(cp)):
            continue
        adv = hmtx[gname][0] * scale
        dx = (1024.0 - adv) / 2.0 if adv < 1000 else 0.0      # centre narrow glyphs
        pen = SVGPathPen(gs, ntos=lambda v: ("%.1f" % v).rstrip("0").rstrip("."))
        gs[gname].draw(TransformPen(pen, (scale, 0, 0, scale, dx, 0)))
        d = pen.getCommands()
        if d:
            out[ch] = d
    name = font["name"].getDebugName(4)
    return out, name, upm


# ------------------------------------------------------------------ dictionaries

_CEDICT = re.compile(r"^(\S+)\s+(\S+)\s+\[([^\]]*)\]\s+/(.*)/\s*$")
_BSP = re.compile(r";\s*Bsp\.:.*$")


def norm_pinyin(p: str) -> str:
    return " ".join(p.replace("u:", "ü").replace("U:", "Ü").split())


def cedict_entries(name: str, german: bool):
    with gzip.open(os.path.join(V, name), "rt", encoding="utf-8-sig") as f:
        for line in f:
            if not line or line[0] == "#":
                continue
            m = _CEDICT.match(line.rstrip("\n"))
            if not m:
                continue
            trad, simp, pin, gloss = m.groups()
            if len(simp) > MAX_WORD or not all(is_han(ord(c)) for c in simp):
                continue
            if german:
                gloss = "/".join(_BSP.sub("", s).strip() for s in gloss.split("/"))
            gloss = "/".join(s for s in gloss.split("/") if s)
            if len(gloss) > GLOSS_MAX:
                gloss = gloss[:GLOSS_MAX].rsplit("/", 1)[0] or gloss[:GLOSS_MAX]
            yield trad, simp, norm_pinyin(pin), gloss


def build_words(con):
    rows: dict[tuple[str, str], list] = {}        # (word, pinyin) -> [en, de, pos]
    order = 0
    n_en = n_de = 0
    for trad, simp, pin, gloss in cedict_entries("cedict.txt.gz", german=False):
        n_en += 1
        for w in {simp, trad}:
            if not all(is_han(ord(c)) for c in w):
                continue
            key = (w, pin)
            if key in rows:
                if gloss and gloss not in rows[key][0]:
                    rows[key][0] = (rows[key][0] + "/" + gloss)[:GLOSS_MAX]
            else:
                rows[key] = [gloss, "", order]
                order += 1
    for trad, simp, pin, gloss in cedict_entries("handedict.u8.gz", german=True):
        n_de += 1
        for w in {simp, trad}:
            if not all(is_han(ord(c)) for c in w):
                continue
            key = (w, pin)
            if key in rows:
                if gloss and gloss not in rows[key][1]:
                    rows[key][1] = (rows[key][1] + "/" + gloss if rows[key][1] else gloss)[:GLOSS_MAX]
            else:
                rows[key] = ["", gloss, order]
                order += 1
    con.executemany("INSERT INTO word(w, pinyin, en, de, pos) VALUES(?,?,?,?,?)",
                    ((w, p, v[0], v[1], v[2]) for (w, p), v in rows.items()))
    return len(rows), n_en, n_de


def build_hanzi(con, chars: set[str]):
    info: dict[str, dict] = {}
    for name in ("dictionaryZhHans.txt", "dictionaryZhHant.txt", "mmah-dictionary.txt"):
        for e in json_lines(name):
            ch = e.get("character", "")
            if len(ch) != 1:
                continue
            d = info.setdefault(ch, {"pinyin": [], "radical": "", "en": ""})
            for p in e.get("pinyin") or []:
                p = py.normalise_user(p)
                if p and p not in d["pinyin"]:
                    d["pinyin"].append(p)
            if not d["radical"] and e.get("radical"):
                d["radical"] = str(e["radical"]).split()[0]
            if not d["en"] and e.get("definition"):
                d["en"] = str(e["definition"])[:GLOSS_MAX]
    con.executemany("INSERT INTO hanzi(ch, pinyin, radical, en, de) VALUES(?,?,?,?,?)",
                    ((ch, " ".join(d["pinyin"]), d["radical"], d["en"], "")
                     for ch, d in info.items() if is_han(ord(ch))))
    return len(info)


def build_books(con, have: set[str]):
    path = os.path.join(V, "school", "memorytome-textbooks.json")
    if not os.path.exists(path):
        return 0, 0
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    n = 0
    eg: dict[str, list[str]] = {}
    for pos, bk in enumerate(data.get("books", [])):
        seen: set[str] = set()
        chars = []
        for c in bk.get("chars", []):
            ch = c.get("text", "") if isinstance(c, dict) else str(c)
            if len(ch) == 1 and is_han(ord(ch)) and ch not in seen:
                seen.add(ch)
                chars.append(ch)
                words = [w for w in (c.get("words") or []) if isinstance(w, str)
                         and 2 <= len(w) <= 4 and all(is_han(ord(x)) for x in w)]
                if words and ch not in eg:
                    eg[ch] = words[:3]
        grade = int(bk.get("grade") or 0)
        term = 1 if bk.get("semester") == "上" else 2
        con.execute("INSERT INTO book(grade, term, kind, lesson, pos, chars) VALUES(?,?,?,?,?,?)",
                    (grade, term, "生字", str(bk.get("title") or ""), pos, "".join(chars)))
        n += len(chars)
    con.executemany("INSERT INTO egword(ch, words) VALUES(?,?)",
                    ((ch, " ".join(ws)) for ch, ws in eg.items()))
    return len(data.get("books", [])), n


# ------------------------------------------------------------------ fonts, logo

LATIN_UNICODES = (list(range(0x20, 0x7F)) + list(range(0xA0, 0x250)) +
                  list(range(0x300, 0x30D)) + list(range(0x1E00, 0x1F00)) +
                  list(range(0x2010, 0x2028)) + [0x2030, 0x2032, 0x2033, 0x2039, 0x203A,
                                                  0x20AC, 0x2192, 0x2190, 0x2713, 0x00D7])


def build_fonts():
    from fontTools import subset
    from fontTools.ttLib import TTFont
    os.makedirs(FONTS, exist_ok=True)
    report = {}
    for src, dst, style in (("Andika-Regular.ttf", "latin-regular.ttf", "Regular"),
                            ("Andika-Bold.ttf", "latin-bold.ttf", "Bold")):
        font = TTFont(os.path.join(V, "andika", src))
        opts = subset.Options()
        opts.layout_features = ["kern", "mark", "mkmk", "ccmp"]
        opts.hinting = False
        opts.notdef_outline = True
        opts.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]
        opts.drop_tables += ["Silf", "Sill", "Glat", "Gloc", "Feat", "DSIG"]
        sub = subset.Subsetter(opts)
        sub.populate(unicodes=LATIN_UNICODES)
        sub.subset(font)
        # a modified version of an OFL font with a reserved name must not carry it
        family = "Zitie Latin"
        for rec in font["name"].names:
            if rec.nameID == 1:
                rec.string = family
            elif rec.nameID == 2:
                rec.string = style
            elif rec.nameID == 3:
                rec.string = f"{family} {style}; subset of Andika 7.000"
            elif rec.nameID == 4:
                rec.string = f"{family} {style}"
            elif rec.nameID == 6:
                rec.string = f"ZitieLatin-{style}"
        font.save(os.path.join(FONTS, dst))
        cmap = font.getBestCmap()
        need = "āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüńňǹḿÄÖÜäöüßĀÁǍÀŌÓǑÒĒÉĚÈ"
        report[dst] = (os.path.getsize(os.path.join(FONTS, dst)),
                       [c for c in need if ord(c) not in cmap])
    with open(os.path.join(V, "andika", "OFL.txt"), encoding="utf-8") as f:
        ofl = f.read()
    with open(os.path.join(FONTS, "OFL.txt"), "w", encoding="utf-8") as f:
        f.write("Zitie Latin is a subset of Andika (SIL International), renamed as the\n"
                "licence requires for modified versions.\n\n" + ofl)
    return report


def build_logo(glyphs: dict):
    """web/logo.svg and web/icon.svg from the outlines of 字 and 帖."""
    def glyph(ch, x, y, size, fill):
        s = size / 1024.0
        paths = "".join(f'<path d="{d}"/>' for d in glyphs[ch][0])
        return (f'<g transform="matrix({s:.5f} 0 0 {-s:.5f} {x:.2f} {y + 900 * s:.2f})" '
                f'fill="{fill}">{paths}</g>')

    red, ink = "#d9463e", "#1d1a16"
    cell = (f'<rect x="1" y="1" width="30" height="30" fill="#fffdf8" stroke="{red}" stroke-width="1.2"/>'
            f'<path d="M1 16H31M16 1V31" stroke="{red}" stroke-width=".6" stroke-dasharray="1.6 1.4" '
            f'opacity=".75" fill="none"/>')
    logo = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 62 32" width="62" height="32">'
            f'{cell}{glyph("字", 3.2, 3.0, 25.6, ink)}{glyph("帖", 33.5, 2.2, 27.6, ink)}</svg>')
    with open(os.path.join(WEB, "logo.svg"), "w", encoding="utf-8") as f:
        f.write(logo)
    icon = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="180" height="180">'
            f'<rect width="180" height="180" fill="#f3ede2"/>'
            f'<rect x="30" y="30" width="120" height="120" fill="#fffdf8" stroke="{red}" stroke-width="4"/>'
            f'<path d="M30 90H150M90 30V150" stroke="{red}" stroke-width="2" stroke-dasharray="6 5" '
            f'opacity=".75" fill="none"/>'
            f'{glyph("字", 39, 38, 102, ink)}</svg>')
    with open(os.path.join(WEB, "icon.svg"), "w", encoding="utf-8") as f:
        f.write(icon)


CREDITS = [
    {"name": "AnimCJK", "by": "FM&SH, 2016-2026", "what": "stroke order (simplified, traditional)",
     "licence": "Arphic Public License; LGPL v3 for the dictionary file",
     "url": "https://github.com/parsimonhi/animCJK"},
    {"name": "Hanzi Writer Data / Make Me a Hanzi", "by": "David Chanin, Shaunak Kishore",
     "what": "stroke order for further characters, radical strokes, definitions",
     "licence": "Arphic Public License; LGPL v3 for the dictionary file",
     "url": "https://github.com/chanind/hanzi-writer-data"},
    {"name": "AR PL UKai, AR PL KaitiM", "by": "Arphic Technology",
     "what": "the Kai typeface all outlines come from; punctuation and rare characters",
     "licence": "Arphic Public License", "url": "https://www.freedesktop.org/wiki/Software/CJKUnifonts/"},
    {"name": "CC-CEDICT", "by": "MDBG and contributors", "what": "readings, English meanings",
     "licence": "CC BY-SA 4.0", "url": "https://www.mdbg.net/chinese/dictionary?page=cc-cedict"},
    {"name": "HanDeDict", "by": "HanDeDict @ Zydeo und Mitwirkende", "what": "German meanings",
     "licence": "CC BY-SA 3.0", "url": "https://handedict.zydeo.net"},
    {"name": "pypinyin", "by": "mozillazg", "what": "pinyin in context", "licence": "MIT",
     "url": "https://github.com/mozillazg/python-pinyin"},
    {"name": "Andika", "by": "SIL International", "what": "the Latin typeface (as the subset Zitie Latin)",
     "licence": "SIL Open Font License 1.1", "url": "https://software.sil.org/andika/"},
    {"name": "School-book character lists", "by": "lm16688/xiaoxuewordslearning via godmoon/MemoryToMe",
     "what": "characters per volume of the mainland primary-school textbooks; a private compilation, "
             "not checked against the printed books",
     "licence": "no licence stated; for use at home only",
     "url": "https://github.com/godmoon/MemoryToMe"},
]


def main():
    t0 = time.time()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript("""
        CREATE TABLE glyph(ch TEXT PRIMARY KEY, strokes BLOB NOT NULL, starts TEXT, rad TEXT,
                           whole INTEGER NOT NULL DEFAULT 0, src TEXT) WITHOUT ROWID;
        CREATE TABLE hanzi(ch TEXT PRIMARY KEY, pinyin TEXT, radical TEXT, en TEXT, de TEXT) WITHOUT ROWID;
        CREATE TABLE word(w TEXT NOT NULL, pinyin TEXT NOT NULL, en TEXT, de TEXT, pos INTEGER);
        CREATE TABLE book(id INTEGER PRIMARY KEY, grade INTEGER, term INTEGER, kind TEXT,
                          lesson TEXT, pos INTEGER, chars TEXT);
        CREATE TABLE egword(ch TEXT PRIMARY KEY, words TEXT) WITHOUT ROWID;
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT) WITHOUT ROWID;
    """)

    graphics, hw, counts = load_graphics()
    n_rad = 0
    for ch, (strokes, starts, src) in graphics.items():
        rad = radical_strokes(ch, strokes, starts, hw)
        n_rad += bool(rad)
        con.execute("INSERT INTO glyph(ch, strokes, starts, rad, whole, src) VALUES(?,?,?,?,0,?)",
                    (ch, pack(strokes), json.dumps(starts, separators=(",", ":")),
                     json.dumps(rad, separators=(",", ":")), src))
    print("stroke data:", counts, "with radical strokes:", n_rad)

    outlines, font_name, upm = font_outlines(set(graphics))
    for ch, d in outlines.items():
        con.execute("INSERT INTO glyph(ch, strokes, starts, rad, whole, src) VALUES(?,?,?,?,1,?)",
                    (ch, pack([d]), "[]", "[]", "ukai"))
    n_p = sum(1 for ch in outlines if not is_han(ord(ch)))
    print(f"outlines from {font_name} (upm {upm}): {len(outlines)} ({n_p} punctuation)")

    n_words, n_en, n_de = build_words(con)
    con.execute("CREATE INDEX word_w ON word(w, pos)")
    print(f"words: {n_words} rows from {n_en} CC-CEDICT and {n_de} HanDeDict entries")

    print("characters with dictionary info:", build_hanzi(con, set(graphics)))
    nb, nc = build_books(con, set(graphics) | set(outlines))
    print(f"school books: {nb} volumes, {nc} characters")
    credits = [c for c in CREDITS if nb or not c["name"].startswith("School-book")]

    fonts = build_fonts()
    print("fonts:", fonts)
    build_logo(graphics)

    con.executemany("INSERT INTO meta(k, v) VALUES(?,?)", [
        ("built", time.strftime("%Y-%m-%d")),
        ("credits", json.dumps(credits, ensure_ascii=False)),
        ("counts", json.dumps({"strokes": len(graphics), "outlines": len(outlines),
                               "words": n_words}, separators=(",", ":"))),
    ])
    con.commit()
    con.execute("VACUUM")
    con.close()
    os.replace(tmp, OUT)
    print(f"{OUT}: {os.path.getsize(OUT) / 1e6:.1f} MB in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
