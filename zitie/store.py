"""Read-only access to the bundled data (data/zitie.sqlite).

Tables (built by tools/build_data.py):
  glyph(ch, strokes, starts, rad, whole)   outlines; whole=1 means no stroke order
  hanzi(ch, pinyin, radical, en, de)       per-character readings and glosses
  word(w, pinyin, en, de, pos)             dictionary words, one row per reading
  book(id, grade, term, kind, lesson, pos, chars)   school-book lists
  egword(ch, words)                        example words per character
  meta(k, v)

glyph.strokes is zlib-compressed JSON.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import zlib
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(os.path.dirname(HERE), "data", "zitie.sqlite")


class Store:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("ZITIE_DB") or DEFAULT_DB
        if not os.path.exists(self.path):
            raise FileNotFoundError(f"data file missing: {self.path}")
        self._local = threading.local()
        self._glyph = lru_cache(maxsize=6000)(self._glyph_uncached)
        self._hanzi = lru_cache(maxsize=6000)(self._hanzi_uncached)
        self._word = lru_cache(maxsize=20000)(self._word_uncached)

    def _db(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
            self._local.con = con
        return con

    # ---------------------------------------------------------- glyphs

    def _glyph_uncached(self, ch: str):
        row = self._db().execute(
            "SELECT strokes, starts, rad, whole FROM glyph WHERE ch = ?", (ch,)).fetchone()
        if not row:
            return None
        return (tuple(json.loads(zlib.decompress(row[0]))),
                tuple(tuple(p) for p in json.loads(row[1] or "[]")),
                tuple(json.loads(row[2] or "[]")),
                bool(row[3]))

    def get(self, ch: str):
        """Outline paths of a character (one per stroke), or None."""
        g = self._glyph(ch)
        return g[0] if g else None

    def n_strokes(self, ch: str) -> int:
        """Number of strokes with a known order; 0 if only an outline exists."""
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

    def _hanzi_uncached(self, ch: str):
        row = self._db().execute(
            "SELECT pinyin, radical, en, de FROM hanzi WHERE ch = ?", (ch,)).fetchone()
        if not row:
            return None
        return {"pinyin": (row[0] or "").split(), "radical": row[1] or "",
                "en": row[2] or "", "de": row[3] or ""}

    def hanzi(self, ch: str):
        return self._hanzi(ch)

    def _word_uncached(self, w: str):
        rows = self._db().execute(
            "SELECT pinyin, en, de FROM word WHERE w = ? ORDER BY pos", (w,)).fetchall()
        return tuple({"pinyin": r[0], "en": r[1] or "", "de": r[2] or ""} for r in rows)

    def word(self, w: str):
        """All dictionary readings of a word, best first; () if unknown."""
        return self._word(w)

    def has_word(self, w: str) -> bool:
        return bool(self._word(w))

    def examples(self, ch: str) -> list[str]:
        row = self._db().execute("SELECT words FROM egword WHERE ch = ?", (ch,)).fetchone()
        return row[0].split() if row and row[0] else []

    # ---------------------------------------------------------- school books

    def books(self):
        rows = self._db().execute(
            "SELECT id, grade, term, kind, lesson, chars FROM book ORDER BY grade, term, kind, pos"
        ).fetchall()
        return [{"id": r[0], "grade": r[1], "term": r[2], "kind": r[3], "lesson": r[4],
                 "chars": r[5]} for r in rows]

    def meta(self) -> dict:
        return dict(self._db().execute("SELECT k, v FROM meta").fetchall())
