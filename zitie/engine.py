"""Spec in, pages out: the part of the app that is the same on the Pi and in a browser.

Nothing here knows about HTTP, SQLite or the file system. The store answers
questions about characters and words; the state remembers the spec of a sheet
under its id (put_sheet, get_sheet).
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import OrderedDict

from . import pinyin as py, resolve, sheets

# what the program itself is built on, named beside the sources of the data
CREDITS = [{"name": "ReportLab", "by": "ReportLab Inc.", "what": "writes the PDF",
            "licence": "BSD", "url": "https://www.reportlab.com/opensource/"}]
PYODIDE = {"name": "Pyodide", "by": "the Pyodide contributors, Mozilla",
           "what": "runs the program in this browser", "licence": "MPL 2.0",
           "url": "https://pyodide.org"}

MAX_PAGES = 40
PREVIEW_PAGES = 2

MODE_NAMES = {
    "de": {"strokes": "Strichfolge", "trace": "Nachspuren", "text": "Text",
           "dictation": "Diktat", "quiz": "Lesequiz", "blank": "Raster"},
    "en": {"strokes": "Stroke-order", "trace": "Tracing", "text": "Text",
           "dictation": "Dictation", "quiz": "Reading-quiz", "blank": "Grid"},
    "zh": {"strokes": "bishun", "trace": "miaozi", "text": "kewen",
           "dictation": "tingxie", "quiz": "rendu", "blank": "kongbai"},
}


class Engine:
    """Spec in, pages out; remembers the last few sheets it laid out."""

    def __init__(self, store, state):
        self.store = store
        self.state = state
        self.cache: OrderedDict[str, dict] = OrderedDict()
        self.lock = threading.Lock()

    @staticmethod
    def canonical(raw: dict) -> dict:
        mode = raw.get("mode") if raw.get("mode") in sheets.MODES else "strokes"
        opts = sheets.norm_opts(mode, raw.get("opts") if isinstance(raw.get("opts"), dict) else {})
        text = str(raw.get("text") or "")[: resolve.MAX_CHARS * 3]
        unit = "word" if raw.get("unit") == "word" else "char"
        over_in = raw.get("over") if isinstance(raw.get("over"), dict) else {}
        over = {}
        for k, v in over_in.items():
            if len(over) >= 400:
                break
            # only what this sheet can use, so an unrelated fix does not change its id
            if isinstance(k, str) and isinstance(v, dict) and 0 < len(k) <= 24 and k in text:
                e = {}
                if isinstance(v.get("p"), str) and v["p"].strip():
                    e["p"] = v["p"].strip()[:120]
                if isinstance(v.get("m"), str):
                    e["m"] = v["m"].strip()[:120]
                if e:
                    over[k] = e
        return {"v": 1, "mode": mode, "text": text, "unit": unit, "over": over, "opts": opts}

    def make(self, spec: dict) -> dict:
        blob = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        sid = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:14]
        with self.lock:
            hit = self.cache.get(sid)
            if hit:
                self.cache.move_to_end(sid)
                return hit
        o = spec["opts"]
        mode = spec["mode"]
        lang = o["meaning"]
        if mode == "text":
            content = resolve.lines_for(spec["text"], lang, spec["over"], self.store)
            flat = [it for line in content for it in line]
        elif mode == "blank":
            content, flat = [], []
        else:
            content = resolve.items_for(spec["text"], mode, spec["unit"], lang,
                                        spec["over"], self.store)
            flat = content
        pages = sheets.build(o, content, self.store)
        truncated = len(pages) > MAX_PAGES
        pages = pages[:MAX_PAGES]
        seen: set[str] = set()
        uniq = []
        for it in flat:
            if it.get("punct") or it["t"] in seen:
                continue
            seen.add(it["t"])
            uniq.append(it)
        res = {"id": sid, "spec": spec, "pages": pages, "truncated": truncated,
               "items": resolve.describe(uniq, self.store),
               "name": file_name(spec, uniq), "title": doc_title(spec, uniq)}
        self.state.put_sheet(sid, blob)
        with self.lock:
            self.cache[sid] = res
            while len(self.cache) > 24:
                self.cache.popitem(last=False)
        return res

    def by_id(self, sid: str):
        with self.lock:
            hit = self.cache.get(sid)
        if hit:
            return hit
        spec = self.state.get_sheet(sid)
        return self.make(spec) if spec else None


def file_name(spec: dict, items: list[dict]) -> str:
    lang = spec["opts"]["lang"]
    base = MODE_NAMES.get(lang, MODE_NAMES["de"])[spec["mode"]]
    syl: list[str] = []
    for it in items:
        for s in it["p"]:
            s = re.sub(r"[^a-z]", "", py.strip_tones(s).lower().replace("ü", "u"))
            if s:
                syl.append(s)
        if len(syl) >= 8:
            break
    name = base + ("-" + "-".join(syl[:8]) if syl else "")
    return re.sub(r"[^A-Za-z0-9\-]", "", name)[:80] or "JingweiPro"


def doc_title(spec: dict, items: list[dict]) -> str:
    lang = spec["opts"]["lang"]
    base = MODE_NAMES.get(lang, MODE_NAMES["de"])[spec["mode"]].replace("-", " ")
    if spec["opts"]["title"]:
        return spec["opts"]["title"]
    chars = " ".join(it["t"] for it in items[:12])
    return f"{base}: {chars}" if chars else base
