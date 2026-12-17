"""Lay out practice sheets: resolved items + options -> list of draw.Page.

Six kinds of sheet:
  strokes    stroke order, one block per character (笔顺帖)
  trace      grey characters or words to write over (描字帖)
  text       sentences / poem lines with pinyin above, then copy rows
  dictation  pinyin and meaning are given, the character is written
  quiz       the character is given, pinyin and meaning are written
  blank      empty grid paper

An item is a dict {"t": text, "p": [pinyin per character], "m": meaning}.
"""
from __future__ import annotations

import random

from .draw import PT, Page, latin_has, latin_width

PAGE_W, PAGE_H = 210.0, 297.0
MARGIN_X = 12.0
MARGIN_TOP = 12.0
MARGIN_BOTTOM = 11.0
GLYPH_FILL = 0.84          # share of a cell the character box takes

MODES = ("strokes", "trace", "text", "dictation", "quiz", "blank")
GRIDS = ("tian", "mi", "fang", "hui", "jiu")

THEMES = {
    #        frame      cell line  guide      new stroke  radical
    "red":   ("#d9463e", "#e2726b", "#e58c86", "#e0312a", "#1f6fd0"),
    "green": ("#2f8f55", "#5cab7b", "#7fbf98", "#e0312a", "#1f6fd0"),
    "black": ("#1a1a1a", "#3a3a3a", "#5c5c5c", "#000000", "#000000"),
}
# tracing grey: generators cluster around 25-35 % black; lighter and darker for
# printers that run pale or heavy
GREYS = {1: "#d4d4d4", 2: "#bcbcbc", 3: "#a0a0a0"}
PREV_STROKE = {1: "#c4c4c4", 2: "#b0b0b0", 3: "#989898"}
INK = "#111111"
SOFT = "#5a5a5a"

LABELS = {
    "de": {"name": "Name", "date": "Datum", "answers": "Lösung",
           "pinyin": "Pinyin", "meaning": "Bedeutung"},
    "en": {"name": "Name", "date": "Date", "answers": "Answers",
           "pinyin": "Pinyin", "meaning": "Meaning"},
    "zh": {"name": "姓名", "date": "日期", "answers": "答案",
           "pinyin": "拼音", "meaning": "意思"},
}

DEFAULTS = {
    "strokes":   {"cols": 11, "steps": "cells", "trace": 2, "rows": 1, "dot": True,
                  "radical": False},
    "trace":     {"cols": 11, "rows": 1, "trace": "all", "model": False, "fade": False},
    "text":      {"cols": 13, "trace_rows": 1, "blank_rows": 1},
    "dictation": {"cols": 11, "answers": False, "shuffle": False},
    "quiz":      {"answers": False, "shuffle": False, "cols": 11},
    "blank":     {"cols": 11, "pages": 1, "pinyin_lines": False},
}
COMMON = {"grid": "tian", "theme": "red", "grey": 2, "pinyin": True, "meaning": "de",
          "title": "", "name_line": False, "fill": True, "lang": "de", "seed": 1}


def _int(v, lo, hi, dflt):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return dflt


def norm_opts(mode: str, raw: dict | None) -> dict:
    """Defaults filled in, every value clamped to something drawable."""
    raw = raw or {}
    if mode not in MODES:
        mode = "strokes"
    o = dict(COMMON)
    o.update(DEFAULTS[mode])
    for k in list(o):
        if k in raw and raw[k] is not None:
            o[k] = raw[k]
    o["mode"] = mode
    o["cols"] = _int(o["cols"], 6, 20, DEFAULTS[mode]["cols"])
    o["grid"] = o["grid"] if o["grid"] in GRIDS else "tian"
    o["theme"] = o["theme"] if o["theme"] in THEMES else "red"
    o["grey"] = _int(o["grey"], 1, 3, 2)
    o["pinyin"] = bool(o["pinyin"])
    o["meaning"] = o["meaning"] if o["meaning"] in ("de", "en") else ""
    o["lang"] = o["lang"] if o["lang"] in LABELS else "de"
    o["title"] = str(o["title"] or "")[:80]
    o["name_line"] = bool(o["name_line"])
    o["fill"] = bool(o["fill"])
    o["seed"] = _int(o["seed"], 0, 10 ** 9, 1)
    if mode == "strokes":
        o["steps"] = o["steps"] if o["steps"] in ("cells", "strip", "none") else "cells"
        o["trace"] = _int(o["trace"], 0, 20, 2)
        o["rows"] = _int(o["rows"], 0, 6, 1)
        o["dot"] = bool(o["dot"])
        o["radical"] = bool(o["radical"])
    elif mode == "trace":
        o["rows"] = _int(o["rows"], 1, 8, 1)
        if o["trace"] not in ("all", "half"):
            o["trace"] = _int(o["trace"], 0, 20, 3)
        o["model"] = bool(o["model"])
        o["fade"] = bool(o["fade"])
    elif mode == "text":
        o["trace_rows"] = _int(o["trace_rows"], 0, 4, 1)
        o["blank_rows"] = _int(o["blank_rows"], 0, 6, 1)
    elif mode in ("dictation", "quiz"):
        o["answers"] = bool(o["answers"])
        o["shuffle"] = bool(o["shuffle"])
    elif mode == "blank":
        o["pages"] = _int(o["pages"], 1, 20, 1)
        o["pinyin_lines"] = bool(o["pinyin_lines"])
    return o


def is_han(ch: str) -> bool:
    cp = ord(ch)
    return (0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or 0x20000 <= cp <= 0x2FA1F
            or 0xF900 <= cp <= 0xFAFF or cp == 0x3007)


CLOSING = set("，。！？、；：”’）》」』】〉…—,.!?;:)")


class Builder:
    def __init__(self, opts: dict, store):
        self.o = opts
        self.store = store
        self.cols = opts["cols"]
        self.width = PAGE_W - 2 * MARGIN_X
        self.cell = self.width / self.cols
        self.gap = max(0.9, self.cell * 0.075)
        self.frame, self.cline, self.guide, self.hot, self.radcol = THEMES[opts["theme"]]
        self.grey = GREYS[opts["grey"]]
        self.prev = PREV_STROKE[opts["grey"]]
        self.mono = opts["theme"] == "black"
        self.lab = LABELS[opts["lang"]]
        self.pages: list[Page] = []
        self.page: Page
        self.y = 0.0
        self.section = ""
        self.new_page()

    # ------------------------------------------------------------ pages

    @property
    def bottom(self) -> float:
        return PAGE_H - MARGIN_BOTTOM

    def new_page(self):
        self.page = Page(PAGE_W, PAGE_H)
        self.pages.append(self.page)
        self.y = MARGIN_TOP
        first = len(self.pages) == 1
        title = self.o["title"]
        if self.section:
            title = (title + "  ·  " if title else "") + self.section
        if (first or self.section) and (title or self.o["name_line"]):
            base = self.y + 4.6
            if title:
                self.rich(MARGIN_X, base, title, 11.5, INK, bold=True,
                          max_w=self.width * (0.52 if self.o["name_line"] else 1.0))
            if self.o["name_line"] and first:
                self.name_line(base)
            self.y += 8.2

    def name_line(self, base: float):
        right = PAGE_W - MARGIN_X
        size = 9.0
        line_w = 34.0
        gap = 1.6
        x = right
        for key, w in (("date", 24.0), ("name", line_w)):
            label = self.lab[key]
            x -= w
            self.page.line(x, base + 0.8, x + w, base + 0.8, "#777777", 0.2)
            lw = self.rich_width(label, size)
            x -= gap + lw
            self.rich(x, base, label, size, SOFT)
            x -= 5.0

    def room(self, h: float) -> bool:
        return self.y + h <= self.bottom + 0.01

    def need(self, h: float):
        if not self.room(h):
            self.new_page()

    @property
    def pitch(self) -> float:
        return self.cell + self.gap

    def finish(self) -> list[Page]:
        n = len(self.pages)
        if n > 1:
            for i, p in enumerate(self.pages, 1):
                p.text(PAGE_W / 2, PAGE_H - 5.2, f"{i} / {n}", 7.0, "#8a8a8a", "middle")
        return self.pages

    def fill_rest(self, strip_above: bool = False):
        """Blank practice rows down to the bottom margin."""
        extra = self.pinyin_strip_h if strip_above else 0.0
        while self.room(extra + self.cell):
            if strip_above:
                self.pinyin_strip(MARGIN_X, self.y, self.cols)
                self.y += extra
            self.cells(MARGIN_X, self.y, self.cols)
            self.y += self.pitch

    # ------------------------------------------------------------ text

    def rich_width(self, s: str, size: float, bold: bool = False) -> float:
        em = size * PT
        w = 0.0
        run = ""
        for ch in s:
            if self._is_glyph(ch):
                if run:
                    w += latin_width(run, size, bold)
                    run = ""
                w += em * 1.03
            elif latin_has(ch) or ch == " ":
                run += ch
        if run:
            w += latin_width(run, size, bold)
        return w

    def _is_glyph(self, ch: str) -> bool:
        return ord(ch) > 0x2E7F and not latin_has(ch) and self.store.get(ch) is not None

    def fit(self, s: str, size: float, max_w: float, bold: bool = False) -> str:
        """Shorten with an ellipsis until it fits."""
        if max_w <= 0:
            return ""
        if self.rich_width(s, size, bold) <= max_w:
            return s
        s = s.rstrip()
        while s and self.rich_width(s + "…", size, bold) > max_w:
            s = s[:-1].rstrip(" ,;/")
        return s + "…" if s else ""

    def rich(self, x: float, y: float, s: str, size: float, color: str = INK,
             bold: bool = False, max_w: float | None = None, anchor: str = "start") -> float:
        """Latin text with Chinese characters drawn as outlines. Returns width."""
        if max_w is not None:
            s = self.fit(s, size, max_w, bold)
        w = self.rich_width(s, size, bold)
        if anchor == "middle":
            x -= w / 2
        elif anchor == "end":
            x -= w
        em = size * PT
        run = ""
        cx = x
        for ch in s:
            if self._is_glyph(ch):
                if run:
                    self.page.text(cx, y, run, size, color, "start", bold)
                    cx += latin_width(run, size, bold)
                    run = ""
                self.page.glyph(ch, cx + em * 0.015, y - em * 0.88, em, color)
                cx += em * 1.03
            elif latin_has(ch) or ch == " ":
                run += ch
        if run:
            self.page.text(cx, y, run, size, color, "start", bold)
        return w

    # ------------------------------------------------------------ grid

    def cells(self, x: float, y: float, n: int, cell: float | None = None):
        """A strip of n empty cells in the chosen grid style."""
        c = cell or self.cell
        p = self.page
        w = n * c
        outer = 0.22 if self.mono else 0.28
        inner = 0.16 if self.mono else 0.2
        gw = 0.1 if self.mono else 0.13
        dash = (0.55, 0.55)
        grid = self.o["grid"]
        if grid in ("tian", "mi"):
            p.line(x, y + c / 2, x + w, y + c / 2, self.guide, gw, dash)
            for i in range(n):
                p.line(x + (i + 0.5) * c, y, x + (i + 0.5) * c, y + c, self.guide, gw, dash)
        if grid == "mi":
            for i in range(n):
                p.line(x + i * c, y, x + (i + 1) * c, y + c, self.guide, gw, dash)
                p.line(x + i * c, y + c, x + (i + 1) * c, y, self.guide, gw, dash)
        elif grid == "jiu":
            for k in (1, 2):
                p.line(x, y + k * c / 3, x + w, y + k * c / 3, self.guide, gw, dash)
            for i in range(n):
                for k in (1, 2):
                    xx = x + (i + k / 3) * c
                    p.line(xx, y, xx, y + c, self.guide, gw, dash)
        elif grid == "hui":
            m = c * 0.2
            for i in range(n):
                p.box(x + i * c + m, y + m, c - 2 * m, c - 2 * m, self.guide, gw, dash)
        for i in range(1, n):
            p.line(x + i * c, y, x + i * c, y + c, self.cline, inner)
        p.box(x, y, w, c, self.frame, outer)

    @property
    def pinyin_strip_h(self) -> float:
        return self.cell * 0.44

    def pinyin_strip(self, x: float, y: float, n: int, cell: float | None = None):
        """Four lines, three spaces: where pinyin is written by hand."""
        c = cell or self.cell
        h = self.pinyin_strip_h if cell is None else c * 0.44
        w = n * c
        p = self.page
        gw = 0.1 if self.mono else 0.13
        p.line(x, y + h / 3, x + w, y + h / 3, self.guide, gw, (0.55, 0.55))
        p.line(x, y + 2 * h / 3, x + w, y + 2 * h / 3, self.guide, gw, (0.55, 0.55))
        for i in range(1, n):
            p.line(x + i * c, y, x + i * c, y + h, self.cline, 0.16 if self.mono else 0.2)
        p.line(x, y, x + w, y, self.frame, 0.22 if self.mono else 0.28)
        p.line(x, y, x, y + h, self.frame, 0.22 if self.mono else 0.28)
        p.line(x + w, y, x + w, y + h, self.frame, 0.22 if self.mono else 0.28)

    def put(self, x: float, y: float, ch: str, color: str = INK, parts=None,
            cell: float | None = None):
        """A character centred in the cell whose top-left is (x, y)."""
        c = cell or self.cell
        if not is_han(ch) and self.store.get(ch) is None:
            if latin_has(ch):
                size = c * 0.5 / PT
                self.page.text(x + c / 2, y + c * 0.68, ch, size, color, "middle")
            return
        g = c * GLYPH_FILL
        off = (c - g) / 2
        self.page.glyph(ch, x + off, y + off, g, color, parts)

    def step(self, x: float, y: float, ch: str, k: int, cell: float | None = None,
             dot: bool = False):
        """Stroke k (1-based) in the highlight colour over strokes 1..k-1."""
        c = cell or self.cell
        parts = []
        if k > 1:
            parts.append((self.prev, range(0, k - 1)))
        parts.append((self.hot, [k - 1]))
        self.put(x, y, ch, parts=parts, cell=c)
        if dot:
            start = self.store.stroke_start(ch, k - 1)
            if start:
                g = c * GLYPH_FILL
                off = (c - g) / 2
                s = g / 1024.0
                px = x + off + start[0] * s
                py = y + off + (900.0 - start[1]) * s
                r = max(0.32, c * 0.028)
                self.page.dot(px, py, r * 1.45, "#ffffff")
                self.page.dot(px, py, r, "#111111")

    # ------------------------------------------------------------ band

    @property
    def band_h(self) -> float:
        return max(4.4, self.cell * 0.3)

    @property
    def pin_pt(self) -> float:
        return max(7.5, min(12.0, self.cell * 0.235 / PT))

    def pinyin_over(self, x: float, y: float, syllables: list[str], cell: float | None = None,
                    color: str = INK, bold: bool = True):
        """One syllable centred over each cell; baseline near the band bottom."""
        c = cell or self.cell
        base = y + self.band_h - 1.25
        for i, syl in enumerate(syllables):
            if not syl:
                continue
            size = self.pin_pt
            w = latin_width(syl, size, bold)
            if w > c - 0.8:
                size *= (c - 0.8) / w
            self.page.text(x + (i + 0.5) * c, base, syl, size, color, "middle", bold)

    def band(self, x: float, y: float, item: dict, n_cells: int):
        """Pinyin over the first cells, meaning to the right of it."""
        o = self.o
        mx = x
        if o["pinyin"] and any(item.get("p") or []):
            self.pinyin_over(x, y, item["p"][:n_cells])
            mx = x + n_cells * self.cell + 1.8
        meaning = item.get("m") or ""
        if o["meaning"] and meaning:
            size = self.pin_pt * 0.84
            self.rich(mx, y + self.band_h - 1.25, meaning, size, SOFT,
                      max_w=MARGIN_X + self.width - mx)

    def has_band(self, items: list[dict]) -> bool:
        o = self.o
        return bool((o["pinyin"] and any(any(i.get("p") or []) for i in items))
                    or (o["meaning"] and any(i.get("m") for i in items)))

    # ------------------------------------------------------------ strokes

    def strokes(self, items: list[dict]):
        o = self.o
        band = self.has_band(items)
        for it in items:
            ch = it["t"][0]
            n = self.store.n_strokes(ch)
            model_parts = None
            if o["radical"] and n:
                rad = set(self.store.radical_strokes(ch))
                if rad and len(rad) < n:
                    model_parts = [(INK, [i for i in range(n) if i not in rad]),
                                   (self.radcol, sorted(rad))]
            seq: list[tuple] = [("model", model_parts)]
            if o["steps"] == "cells":
                seq += [("step", k) for k in range(1, n + 1)]
            seq += [("trace",)] * o["trace"]
            rows: list[list[tuple]] = []
            cur: list[tuple] = []
            for c in seq:
                if len(cur) == self.cols:
                    rows.append(cur)
                    cur = [("blank",)]          # continuation rows start one cell in
                cur.append(c)
            rows.append(cur)
            for _ in range(o["rows"]):
                rows.append([("trace",)] * min(o["trace"], self.cols))
            strip = o["steps"] == "strip" and n > 0
            strip_h = self.strip_height(n) if strip else 0.0
            h = (self.band_h if band else 0.0) + strip_h + len(rows) * self.pitch
            self.need(h)
            if band:
                self.band(MARGIN_X, self.y, it, 1)
                self.y += self.band_h
            if strip:
                self.step_strip(MARGIN_X, self.y, ch, n)
                self.y += strip_h
            for row in rows:
                self.cells(MARGIN_X, self.y, self.cols)
                for i, c in enumerate(row):
                    x = MARGIN_X + i * self.cell
                    if c[0] == "model":
                        self.put(x, self.y, ch, INK, c[1])
                    elif c[0] == "step":
                        self.step(x, self.y, ch, c[1], dot=o["dot"])
                    elif c[0] == "trace":
                        self.put(x, self.y, ch, self.grey)
                self.y += self.pitch
        if o["fill"]:
            self.fill_rest()

    STRIP_BOX = 6.2

    def strip_height(self, n: int) -> float:
        per_row = max(1, int(self.width // (self.STRIP_BOX + 0.5)))
        lines = (n + per_row - 1) // per_row
        return lines * (self.STRIP_BOX + 0.9) + 0.6

    def step_strip(self, x: float, y: float, ch: str, n: int):
        """Small stroke-by-stroke figures in a line, no grid."""
        b = self.STRIP_BOX
        per_row = max(1, int(self.width // (b + 0.5)))
        for k in range(1, n + 1):
            i = (k - 1) % per_row
            r = (k - 1) // per_row
            parts = []
            if k > 1:
                parts.append((self.prev, range(0, k - 1)))
            parts.append((self.hot, [k - 1]))
            self.page.glyph(ch, x + i * (b + 0.5), y + r * (b + 0.9), b, INK, parts)

    # ------------------------------------------------------------ trace

    def trace(self, items: list[dict]):
        o = self.o
        band = self.has_band(items)
        for it in items:
            chars = list(it["t"])
            for start in range(0, len(chars), self.cols):       # absurdly long words
                part = chars[start:start + self.cols]
                pin = (it.get("p") or [])[start:start + self.cols]
                L = len(part)
                units = max(1, self.cols // L)
                if o["trace"] == "all":
                    n_trace = units
                elif o["trace"] == "half":
                    n_trace = (units + 1) // 2
                else:
                    n_trace = min(units, o["trace"])
                first = start == 0
                h = (self.band_h if band and first else 0.0) + o["rows"] * self.pitch
                self.need(h)
                if band and first:
                    self.band(MARGIN_X, self.y, {"p": pin, "m": it.get("m")}, L)
                    self.y += self.band_h
                for _ in range(o["rows"]):
                    self.cells(MARGIN_X, self.y, self.cols)
                    u = 0
                    if o["model"]:
                        for j, ch in enumerate(part):
                            self.put(MARGIN_X + j * self.cell, self.y, ch, INK)
                        u = 1
                    drawn = 0
                    while u < units and drawn < n_trace - (1 if o["model"] else 0):
                        col = self.grey
                        if o["fade"] and n_trace > 1:
                            col = _mix(self.grey, "#ececec", drawn / max(1, n_trace - 1))
                        for j, ch in enumerate(part):
                            self.put(MARGIN_X + (u * L + j) * self.cell, self.y, ch, col)
                        u += 1
                        drawn += 1
                    self.y += self.pitch
        if o["fill"]:
            self.fill_rest()

    # ------------------------------------------------------------ text

    def text(self, lines: list[list[dict]]):
        o = self.o
        show_pin = o["pinyin"]
        for li, line in enumerate(lines):
            flat: list[tuple[str, str]] = []
            for it in line:
                ps = it.get("p") or []
                for i, ch in enumerate(it["t"]):
                    flat.append((ch, ps[i] if i < len(ps) else ""))
            if not flat:
                continue
            segs: list[list[tuple[str, str, str]]] = []      # (char, pinyin, trailing punct)
            cur: list[tuple[str, str, str]] = []
            for ch, pin in flat:
                if ch.isspace():
                    continue
                if len(cur) == self.cols:
                    if ch in CLOSING and not cur[-1][2]:
                        # punctuation never starts a row; it shares the last cell
                        cur[-1] = (cur[-1][0], cur[-1][1], ch)
                        continue
                    segs.append(cur)
                    cur = []
                cur.append((ch, pin, ""))
            if cur:
                segs.append(cur)
            if li and self.y > MARGIN_TOP + 10:
                self.y += self.cell * 0.22
            for seg in segs:
                band = show_pin and any(p for _c, p, _t in seg)
                n_rows = 1 + o["trace_rows"] + o["blank_rows"]
                h = (self.band_h if band else 0.0) + n_rows * self.pitch
                self.need(h)
                if band:
                    self.pinyin_over(MARGIN_X, self.y, [p for _c, p, _t in seg], bold=False)
                    self.y += self.band_h
                for r in range(1 + o["trace_rows"]):
                    col = INK if r == 0 else self.grey
                    self.cells(MARGIN_X, self.y, self.cols)
                    for i, (ch, _p, tail) in enumerate(seg):
                        x = MARGIN_X + i * self.cell
                        self.put(x, self.y, ch, col)
                        if tail:
                            g = self.cell * 0.42
                            self.page.glyph(tail, x + self.cell - g * 0.86,
                                            self.y + self.cell - g * 1.02, g, col)
                    self.y += self.pitch
                for _ in range(o["blank_rows"]):
                    self.cells(MARGIN_X, self.y, self.cols)
                    self.y += self.pitch
        if o["fill"]:
            self.fill_rest()

    # ------------------------------------------------------------ dictation

    def dictation(self, items: list[dict], answers: bool = False):
        o = self.o
        show_m = bool(o["meaning"]) and any(i.get("m") for i in items)
        m_h = 4.4 if show_m else 0.0
        gap_x = self.cell * 0.42
        row_h = self.band_h + self.cell + m_h + self.gap * 1.6
        x = MARGIN_X
        right = MARGIN_X + self.width
        self.need(row_h)
        for it in items:
            chars = [c for c in it["t"] if not c.isspace()]
            pins = it.get("p") or []
            for start in range(0, len(chars), self.cols):
                part = chars[start:start + self.cols]
                w = len(part) * self.cell
                if x > MARGIN_X and x + w > right + 0.01:
                    x = MARGIN_X
                    self.y += row_h
                    self.need(row_h)
                self.pinyin_over(x, self.y, pins[start:start + len(part)])
                yc = self.y + self.band_h
                self.cells(x, yc, len(part))
                if answers:
                    for j, ch in enumerate(part):
                        self.put(x + j * self.cell, yc, ch, INK)
                if show_m and start == 0 and it.get("m"):
                    # the meaning may run under the gap, but not into the next item
                    size = max(6.5, self.pin_pt * 0.74)
                    self.rich(x + 0.3, yc + self.cell + 3.3, it["m"], size, SOFT,
                              max_w=w + gap_x - 1.2)
                x += w + gap_x
        self.y += row_h

    # ------------------------------------------------------------ quiz

    def quiz(self, items: list[dict], answers: bool = False):
        o = self.o
        max_len = max((len(i["t"]) for i in items), default=1)
        two = max_len <= 2
        g = 10.5 if max_len <= 4 else 8.5
        row_h = 13.0
        col_w = (self.width - (8.0 if two else 0.0)) / (2 if two else 1)
        glyph_w = min(max_len, 8) * g + 3.0
        pin_w = min(38.0 if two else 52.0, (col_w - glyph_w) * 0.45)
        head = 5.0
        per_col = max(1, int((self.bottom - self.y - head) // row_h))
        idx = 0
        while idx < len(items):
            if not self.room(head + row_h):
                self.new_page()
                per_col = max(1, int((self.bottom - self.y - head) // row_h))
            ncol = 2 if two else 1
            y0 = self.y
            for c in range(ncol):
                x0 = MARGIN_X + c * (col_w + 8.0)
                chunk = items[idx: idx + per_col]
                if not chunk:
                    break
                xp = x0 + glyph_w
                xm = xp + pin_w + 3.0
                self.rich(xp, y0 + 3.2, self.lab["pinyin"], 7.0, "#8a8a8a")
                self.rich(xm, y0 + 3.2, self.lab["meaning"], 7.0, "#8a8a8a")
                y = y0 + head
                for it in chunk:
                    for j, ch in enumerate(it["t"][:8]):
                        self.page.glyph(ch, x0 + j * g, y + (row_h - g) / 2 - 0.6, g, INK)
                    base = y + row_h - 3.4
                    self.page.line(xp, base, xp + pin_w, base, "#8f8f8f", 0.2)
                    self.page.line(xm, base, x0 + col_w, base, "#8f8f8f", 0.2)
                    if answers:
                        pin = " ".join(p for p in (it.get("p") or []) if p)
                        self.rich(xp + 0.6, base - 1.1, pin, 10.0, INK, max_w=pin_w - 1.0)
                        self.rich(xm + 0.6, base - 1.1, it.get("m") or "", 9.0, INK,
                                  max_w=x0 + col_w - xm - 1.0)
                    y += row_h
                idx += len(chunk)
            self.y = y0 + head + min(per_col, max(1, len(items))) * row_h
            if idx < len(items):
                self.new_page()
                per_col = max(1, int((self.bottom - self.y - head) // row_h))

    # ------------------------------------------------------------ blank

    def blank(self):
        o = self.o
        for i in range(o["pages"]):
            if i:
                self.new_page()
            self.fill_rest(strip_above=o["pinyin_lines"])


def _mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def build(opts: dict, content, store) -> list[Page]:
    """content: list of items, or for mode 'text' a list of lines of items."""
    o = opts
    mode = o["mode"]
    b = Builder(o, store)
    if mode == "blank":
        b.blank()
        return b.finish()
    if mode == "text":
        b.text(content)
        return b.finish()
    items = list(content)
    if mode in ("dictation", "quiz") and o["shuffle"]:
        random.Random(o["seed"]).shuffle(items)
    if not items:
        if o["fill"]:
            b.fill_rest()
        return b.finish()
    if mode == "strokes":
        b.strokes(items)
    elif mode == "trace":
        b.trace(items)
    elif mode == "dictation":
        b.dictation(items)
        if o["answers"]:
            b.section = b.lab["answers"]
            b.new_page()
            b.dictation(items, answers=True)
    elif mode == "quiz":
        b.quiz(items)
        if o["answers"]:
            b.section = b.lab["answers"]
            b.new_page()
            b.quiz(items, answers=True)
    return b.finish()
