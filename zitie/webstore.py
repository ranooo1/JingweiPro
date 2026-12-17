"""The data as the static online version has it: one small file per character.

tools/build_site.py writes data/c/<hex>/<hex>.json for every character: its
outline, its readings, and the dictionary words that begin with it. That is
everything a sheet asks about a character, so a sheet of twelve characters
costs twelve small requests and no database.

`get(path)` returns the text of a file of the site, or None.
"""
from __future__ import annotations

import base64
import json
import zlib


def path_of(ch: str) -> str:
    h = f"{ord(ch):04x}"
    return f"data/c/{h[:-2]}/{h[-2:]}.json"


class WebStore:
    """Answers what store.Store answers, from those files."""

    def __init__(self, get, have: str, meta: dict):
        self._get = get
        self._have = set(have)
        self._meta = meta
        self._c: dict[str, dict] = {}
        self._g: dict[str, tuple | None] = {}

    def _char(self, ch: str) -> dict:
        e = self._c.get(ch)
        if e is None:
            e = {}
            if ch in self._have:
                text = self._get(path_of(ch))
                if text:
                    e = json.loads(text)
            self._c[ch] = e
        return e

    # ---------------------------------------------------------- glyphs

    def _glyph(self, ch: str):
        if ch in self._g:
            return self._g[ch]
        g = self._char(ch).get("g") if len(ch) == 1 else None
        out = None
        if g:
            out = (tuple(json.loads(zlib.decompress(base64.b64decode(g[0])))),
                   tuple(tuple(p) for p in json.loads(g[1] or "[]")),
                   tuple(json.loads(g[2] or "[]")),
                   bool(g[3]))
        self._g[ch] = out
        return out

    def get(self, ch: str):
        g = self._glyph(ch)
        return g[0] if g else None

    def n_strokes(self, ch: str) -> int:
        g = self._glyph(ch)
        return 0 if not g or g[3] else len(g[0])

    def stroke_start(self, ch: str, i: int):
        g = self._glyph(ch)
        if not g or g[3] or i >= len(g[1]):
            return None
        return g[1][i]

    def radical_strokes(self, ch: str):
        g = self._glyph(ch)
        return g[2] if g and not g[3] else ()

    # ---------------------------------------------------------- dictionary

    def hanzi(self, ch: str):
        h = self._char(ch).get("h") if len(ch) == 1 else None
        if not h:
            return None
        return {"pinyin": (h[0] or "").split(), "radical": h[1] or "",
                "en": h[2] or "", "de": h[3] or ""}

    def word(self, w: str):
        if not w:
            return ()
        rows = self._char(w[0]).get("w", {}).get(w) or ()
        return tuple({"pinyin": r[0], "en": r[1] or "", "de": r[2] or ""} for r in rows)

    def has_word(self, w: str) -> bool:
        return bool(self.word(w))

    def books(self):
        return []

    def meta(self) -> dict:
        return dict(self._meta)
