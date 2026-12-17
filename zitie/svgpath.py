"""Parse SVG path data into absolute move/line/cubic/close segments.

The stroke data uses M, L, Q, C and Z; glyph outlines taken from a TrueType
font add nothing new. Relative commands and H/V/S/T are handled as well so a
different data source does not break the PDF side. Arcs are not supported.
"""
from __future__ import annotations

import re
from functools import lru_cache

_TOKEN = re.compile(r"([MmLlHhVvCcSsQqTtZzAa])|(-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "Z": 0}

Segment = tuple  # ('M', x, y) | ('L', x, y) | ('C', x1, y1, x2, y2, x, y) | ('Z',)


@lru_cache(maxsize=4096)
def parse(d: str) -> tuple[Segment, ...]:
    tokens = _TOKEN.findall(d)
    out: list[Segment] = []
    i = 0
    cmd = ""
    x = y = 0.0            # current point
    sx = sy = 0.0          # subpath start
    px = py = None         # previous control point (for S/T)
    prev = ""
    n = len(tokens)
    while i < n:
        letter, number = tokens[i]
        if letter:
            cmd = letter
            i += 1
            if cmd in "Zz":
                out.append(("Z",))
                x, y = sx, sy
                px = py = None
                prev = "Z"
                continue
        elif not cmd:
            raise ValueError("path data starts with a number")
        up = cmd.upper()
        if up == "A":
            raise ValueError("arc segments are not supported")
        need = _ARGS[up]
        if i + need > n:
            raise ValueError("path data ends inside a command")
        try:
            a = [float(tokens[i + k][1]) for k in range(need)]
        except ValueError as exc:
            raise ValueError("path command is missing arguments") from exc
        i += need
        rel = cmd.islower()
        if up == "M":
            x, y = (x + a[0], y + a[1]) if rel else (a[0], a[1])
            sx, sy = x, y
            out.append(("M", x, y))
            cmd = "l" if rel else "L"   # further pairs are implicit line-tos
            px = py = None
        elif up == "L":
            x, y = (x + a[0], y + a[1]) if rel else (a[0], a[1])
            out.append(("L", x, y))
            px = py = None
        elif up == "H":
            x = x + a[0] if rel else a[0]
            out.append(("L", x, y))
            px = py = None
        elif up == "V":
            y = y + a[0] if rel else a[0]
            out.append(("L", x, y))
            px = py = None
        elif up == "C":
            if rel:
                a = [a[0] + x, a[1] + y, a[2] + x, a[3] + y, a[4] + x, a[5] + y]
            out.append(("C", *a))
            px, py = a[2], a[3]
            x, y = a[4], a[5]
        elif up == "S":
            if rel:
                a = [a[0] + x, a[1] + y, a[2] + x, a[3] + y]
            if prev in ("C", "S") and px is not None:
                c1x, c1y = 2 * x - px, 2 * y - py
            else:
                c1x, c1y = x, y
            out.append(("C", c1x, c1y, a[0], a[1], a[2], a[3]))
            px, py = a[0], a[1]
            x, y = a[2], a[3]
        elif up in ("Q", "T"):
            if up == "Q":
                if rel:
                    a = [a[0] + x, a[1] + y, a[2] + x, a[3] + y]
                qx, qy, ex, ey = a
            else:
                if rel:
                    a = [a[0] + x, a[1] + y]
                if prev in ("Q", "T") and px is not None:
                    qx, qy = 2 * x - px, 2 * y - py
                else:
                    qx, qy = x, y
                ex, ey = a
            # quadratic -> cubic
            out.append(("C",
                        x + 2.0 / 3.0 * (qx - x), y + 2.0 / 3.0 * (qy - y),
                        ex + 2.0 / 3.0 * (qx - ex), ey + 2.0 / 3.0 * (qy - ey),
                        ex, ey))
            px, py = qx, qy
            x, y = ex, ey
        prev = up
    return tuple(out)


def bbox(d: str) -> tuple[float, float, float, float]:
    """Loose bounding box (control points included)."""
    xs: list[float] = []
    ys: list[float] = []
    for seg in parse(d):
        vals = seg[1:]
        xs.extend(vals[0::2])
        ys.extend(vals[1::2])
    if not xs:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))
