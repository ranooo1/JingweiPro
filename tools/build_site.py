#!/usr/bin/env python3
"""Build the static online version of JingweiPro into site/.

A folder any web server can serve as it is (GitHub Pages does): the same page
as on a Pi, the same Python engine running in the browser (Pyodide), and the
data cut into one small file per character.

Needs:  data/zitie.sqlite        tools/fetch_data.sh, then tools/build_data.py
        vendor-web/              tools/fetch_web.sh

Left out on purpose: lists taken from textbooks (school books, course books).
They are not open data.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import sqlite3
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "zitie.sqlite")
WEB = os.path.join(ROOT, "web")
VENDOR = os.path.join(ROOT, "vendor-web")
OUT = os.path.join(ROOT, "site")

ENGINE = ["__init__.py", "engine.py", "sheets.py", "draw.py", "resolve.py", "pinyin.py",
          "svgpath.py", "webstore.py", "browser.py",
          "fonts/latin-regular.ttf", "fonts/latin-bold.ttf"]
PYODIDE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip",
           "pyodide-lock.json"]

LICENCES = """JingweiPro - what this site is made of, and under which licences
================================================================

The program
  JingweiPro itself                 MIT License, see MIT.txt
  Pyodide (Python in the browser)   Mozilla Public License 2.0; unchanged, source at
                                    https://github.com/pyodide/pyodide
                                    It contains CPython (Python Software Foundation License).
  ReportLab (PDF)                   BSD License; unchanged, its licence is inside py/reportlab.whl
                                    https://www.reportlab.com/opensource/
  pypinyin (readings in context)    MIT License; unchanged, its licence is inside py/pypinyin.whl
                                    https://github.com/mozillazg/python-pinyin

The typeface
  "Zitie Latin", in py/zitie.zip: a subset of Andika by SIL International, renamed
  as its licence asks. SIL Open Font License 1.1, see OFL.txt.

The data (data/c/*/*.json, one file per character)
  "g"  the outline of the character, stroke by stroke where the order is known.
       From AnimCJK (https://github.com/parsimonhi/animCJK), Hanzi Writer Data
       (https://github.com/chanind/hanzi-writer-data) and Make Me a Hanzi
       (https://github.com/skishore/makemeahanzi), all derived from the Arphic
       fonts; whole outlines without stroke order from the font AR PL UKai.
       Arphic Public License, see ARPHIC-PL.txt. Changed here: converted,
       scaled to one coordinate system, compressed.
  "h"  readings, radical and a short meaning per character. From the dictionary
       files of AnimCJK and Make Me a Hanzi (GNU Lesser General Public License 3
       or later, see LGPL-3.0.txt and GPL-3.0.txt) and from HanDeDict. Changed
       here: reduced to reading, radical and a short meaning.
  "w"  words that begin with the character: reading, English, German.
       English from CC-CEDICT (https://www.mdbg.net/chinese/dictionary?page=cc-cedict),
       Creative Commons Attribution-ShareAlike 4.0,
       https://creativecommons.org/licenses/by-sa/4.0/
       German from HanDeDict (https://handedict.zydeo.net),
       Creative Commons Attribution-ShareAlike 3.0,
       https://creativecommons.org/licenses/by-sa/3.0/
       Changed here: reduced to reading and meaning, sorted, regrouped by first
       character. This derived data is offered under the same two licences.
"""


def write(path: str, data: bytes | str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode, kw = ("wb", {}) if isinstance(data, bytes) else ("w", {"encoding": "utf-8"})
    with open(path, mode, **kw) as f:
        f.write(data)


def char_path(ch: str) -> str:              # the same rule as zitie/webstore.py and web/worker.js
    h = f"{ord(ch):04x}"
    return os.path.join("data", "c", h[:-2], h[-2:] + ".json")


def build_data(con) -> tuple[int, int]:
    chars: dict[str, dict] = {}
    for ch, strokes, starts, rad, whole in con.execute(
            "SELECT ch, strokes, starts, rad, whole FROM glyph"):
        chars.setdefault(ch, {})["g"] = [base64.b64encode(strokes).decode("ascii"),
                                         starts or "", rad or "", int(whole)]
    for ch, pinyin, radical, en, de in con.execute("SELECT ch, pinyin, radical, en, de FROM hanzi"):
        chars.setdefault(ch, {})["h"] = [pinyin or "", radical or "", en or "", de or ""]
    for w, pinyin, en, de in con.execute("SELECT w, pinyin, en, de FROM word ORDER BY w, pos, rowid"):
        if w:
            chars.setdefault(w[0], {}).setdefault("w", {}).setdefault(w, []).append(
                [pinyin, en or "", de or ""])
    total = 0
    for ch, entry in chars.items():
        blob = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
        write(os.path.join(OUT, char_path(ch)), blob)
        total += len(blob.encode("utf-8"))
    write(os.path.join(OUT, "data", "have.txt"), "".join(sorted(chars)))
    meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
    credits = [c for c in json.loads(meta.get("credits") or "[]")
               if "school" not in c.get("name", "").lower()]
    write(os.path.join(OUT, "data", "meta.json"),
          json.dumps({"built": time.strftime("%Y-%m-%d"), "credits": credits}, ensure_ascii=False))
    return len(chars), total


def build_engine():
    with zipfile.ZipFile(os.path.join(OUT, "py", "zitie.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for name in ENGINE:
            z.write(os.path.join(ROOT, "zitie", name), "zitie/" + name)
        # reportlab imports Pillow for bitmap pictures, which a practice sheet never has.
        # An empty stand-in spares every visitor the real thing.
        z.writestr("PIL/__init__.py", '"""Stand-in: JingweiPro draws vectors only."""\n')
        z.writestr("PIL/Image.py", '"""Stand-in: JingweiPro draws vectors only."""\n')


def main():
    for need in (DB, os.path.join(VENDOR, "pyodide", "pyodide.asm.wasm"),
                 os.path.join(VENDOR, "reportlab.whl"), os.path.join(VENDOR, "pypinyin.whl")):
        if not os.path.exists(need):
            sys.exit(f"missing: {os.path.relpath(need, ROOT)} (see the top of this file)")
    t0 = time.time()
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(WEB, OUT, ignore=shutil.ignore_patterns(".DS_Store"))
    write(os.path.join(OUT, "config.js"),
          "// The static online version: the sheets are made in this browser.\n"
          "window.JW = { local: true };\n")
    write(os.path.join(OUT, ".nojekyll"), "")
    for name in PYODIDE:
        os.makedirs(os.path.join(OUT, "pyodide"), exist_ok=True)
        shutil.copyfile(os.path.join(VENDOR, "pyodide", name), os.path.join(OUT, "pyodide", name))
    os.makedirs(os.path.join(OUT, "py"), exist_ok=True)
    for name in ("reportlab.whl", "pypinyin.whl"):
        shutil.copyfile(os.path.join(VENDOR, name), os.path.join(OUT, "py", name))
    build_engine()
    for name in ("latin-regular.ttf", "latin-bold.ttf"):        # the page itself shows pinyin in it
        os.makedirs(os.path.join(OUT, "fonts"), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "zitie", "fonts", name), os.path.join(OUT, "fonts", name))
    write(os.path.join(OUT, "licenses", "README.txt"), LICENCES)
    shutil.copyfile(os.path.join(ROOT, "zitie", "fonts", "OFL.txt"), os.path.join(OUT, "licenses", "OFL.txt"))
    shutil.copyfile(os.path.join(ROOT, "LICENSE"), os.path.join(OUT, "licenses", "MIT.txt"))
    for name in ("ARPHIC-PL.txt", "LGPL-3.0.txt", "GPL-3.0.txt"):
        shutil.copyfile(os.path.join(ROOT, "licenses", name), os.path.join(OUT, "licenses", name))

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    n, size = build_data(con)
    con.close()

    files = sum(len(fs) for _, _, fs in os.walk(OUT))
    weight = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)
    print(f"site/: {files} files, {weight / 1e6:.0f} MB; {n} characters, {size / 1e6:.0f} MB of data; "
          f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
