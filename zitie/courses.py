"""Course books: their volumes and lessons, and what each lesson teaches.

A course file (zitie/courses.json, or the file ZITIE_COURSES names) lists the
lesson titles of the books a household learns from; courses.example.json shows
the form. Without one there are no course books. The characters of a lesson
mostly do not come with the file: nobody publishes them as a list, so they are
typed in once, from the book, and kept on the Pi with the saved lists.
"""
from __future__ import annotations

import functools
import json
import os

from .sheets import is_han

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_ITEMS = 80          # per lesson
MAX_WORD = 6            # a longer run of characters is a row of characters, not a word


@functools.lru_cache(maxsize=1)
def load() -> list[dict]:
    path = os.environ.get("ZITIE_COURSES") or os.path.join(HERE, "courses.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)["courses"]


def clean(text) -> str:
    """What somebody typed for a lesson, as items with one space between them.

    '生刀这笔' is four characters, '学生、刀 这' a word and two characters:
    typed without anything in between, every character stands alone.
    """
    raw = str(text or "")[:2000]
    runs, cur = [], ""
    for ch in raw:
        if is_han(ch):
            cur += ch
        elif cur:
            runs.append(cur)
            cur = ""
    if cur:
        runs.append(cur)
    apart = len(runs) > 1 or (runs and raw.strip() != runs[0])
    items, seen = [], set()
    for run in runs:
        for it in ([run] if apart and len(run) <= MAX_WORD else list(run)):
            if it not in seen:
                seen.add(it)
                items.append(it)
    return " ".join(items[:MAX_ITEMS])


def has(course: str, vol: int, no: int) -> bool:
    for c in load():
        if c["id"] == course:
            for v in c["volumes"]:
                if v["vol"] == vol:
                    return 1 <= no <= len(v["lessons"])
    return False


def view(own: dict) -> list[dict]:
    """The courses as the phone shows them; own maps (course, vol, no) to typed-in items."""
    out = []
    for c in load():
        vols = []
        for v in c["volumes"]:
            lessons = []
            for no, (title, seed) in enumerate(v["lessons"], 1):
                mine = own.get((c["id"], v["vol"], no))
                lessons.append({"no": no, "title": title, "own": mine is not None,
                                "items": seed if mine is None else mine})
            vols.append({"vol": v["vol"], "lessons": lessons})
        out.append({"id": c["id"], "title": c["title"], "en": c["en"], "by": c["by"], "volumes": vols})
    return out


def credits() -> list[dict]:
    return [{"name": f'{c["title"]} ({c["en"]})', "by": c["by"],
             "what": "lesson titles; the characters of a lesson are typed in at home",
             "licence": "the book is under copyright; for use at home only", "url": ""}
            for c in load()]
