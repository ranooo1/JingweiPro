"""JingweiPro in a browser: what the web worker calls (Pyodide).

The same engine as on the Pi. What differs is where the data comes from (small
files of the site instead of SQLite) and that nothing is kept: a sheet lives
as long as the page is open.
"""
from __future__ import annotations

import json

from js import jwGet                 # worker.js: the text of a file of this site, or None

from . import __version__, draw, pinyin as py
from .engine import CREDITS, PREVIEW_PAGES, PYODIDE, Engine
from .webstore import WebStore


class _Specs:
    """The specs of this visit's sheets, so a page or the PDF can be asked for by id."""

    def __init__(self):
        self.d: dict[str, str] = {}

    def put_sheet(self, sid: str, blob: str):
        self.d.pop(sid, None)
        self.d[sid] = blob
        while len(self.d) > 200:
            self.d.pop(next(iter(self.d)))

    def get_sheet(self, sid: str):
        blob = self.d.get(sid)
        return json.loads(blob) if blob else None


_meta = json.loads(jwGet("data/meta.json") or "{}")
_store = WebStore(jwGet, jwGet("data/have.txt") or "", _meta)
_engine = Engine(_store, _Specs())


def sheet(spec_json: str) -> str:
    res = _engine.make(_engine.canonical(json.loads(spec_json)))
    pages = res["pages"]
    return json.dumps({
        "id": res["id"], "pages": len(pages), "truncated": res["truncated"],
        "name": res["name"], "items": res["items"], "pdf": "",
        "svg": [draw.to_svg(p, _store, prefix=f"p{i}")
                for i, p in enumerate(pages[:PREVIEW_PAGES])],
    }, ensure_ascii=False)


def svg(sid: str, n: int) -> str:
    res = _engine.by_id(sid)
    if not res or not (0 <= n < len(res["pages"])):
        raise KeyError("unknown page")
    return draw.to_svg(res["pages"][n], _store, prefix=f"p{n}")


def pdf(sid: str) -> bytes:
    res = _engine.by_id(sid)
    if not res:
        raise KeyError("unknown sheet")
    return draw.to_pdf(res["pages"], _store, title=res["title"],
                       subject="Chinese handwriting practice", creator="JingweiPro")


def pinyin(text: str) -> str:
    """What somebody typed as a reading (guo4), in display form."""
    return py.normalise_user(str(text))[:120]


def info() -> str:
    return json.dumps({"version": __version__, "addresses": [], "port": 0, "host": "",
                       "credits": json.dumps(_meta.get("credits", []) + CREDITS + [PYODIDE],
                                             ensure_ascii=False),
                       "built": _meta.get("built", "")}, ensure_ascii=False)
