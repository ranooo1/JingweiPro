"""Pages as lists of drawing operations, and two ways to write them out.

A sheet is laid out once (sheets.py) into Page objects. The same pages then
become the PDF (reportlab) and the SVG preview shown on the phone, so what is
seen is what is printed.

Units: millimetres, origin top-left, y pointing down. Text sizes are points.

Characters are never set in a CJK font. They are drawn from stroke outlines
(glyph space: 1024 units, y up, box from -124 to 900), each stroke defined
once per document and referenced wherever it is used.
"""
from __future__ import annotations

import io
import os
from xml.sax.saxutils import escape

from . import svgpath

MM = 72.0 / 25.4
PT = 25.4 / 72.0          # one point in mm
EM = 1024.0
ASCENT = 900.0
DESCENT = 124.0

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FONT_REGULAR = "ZitieLatin"
FONT_BOLD = "ZitieLatin-Bold"
_FONT_FILES = {FONT_REGULAR: "latin-regular.ttf", FONT_BOLD: "latin-bold.ttf"}
_fonts_ready = False


def ensure_fonts() -> None:
    """Register the embedded Latin font with reportlab (once per process)."""
    global _fonts_ready
    if _fonts_ready:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for name, fn in _FONT_FILES.items():
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, fn)))
    _fonts_ready = True


def latin_width(s: str, size_pt: float, bold: bool = False) -> float:
    """Width in mm of a string set in the Latin font."""
    ensure_fonts()
    from reportlab.pdfbase import pdfmetrics
    return pdfmetrics.stringWidth(s, FONT_BOLD if bold else FONT_REGULAR, size_pt) * PT


def latin_has(ch: str) -> bool:
    ensure_fonts()
    from reportlab.pdfbase import pdfmetrics
    face = pdfmetrics.getFont(FONT_REGULAR).face
    return ord(ch) in face.charToGlyph


class Page:
    def __init__(self, w: float = 210.0, h: float = 297.0):
        self.w = w
        self.h = h
        self.lines: dict[tuple, list[tuple[float, float, float, float]]] = {}
        self.ops: list[tuple] = []

    # grid lines; always drawn underneath everything else
    def line(self, x1, y1, x2, y2, color="#000000", width=0.2, dash=None):
        key = (color, round(width, 3), tuple(dash) if dash else None)
        self.lines.setdefault(key, []).append((x1, y1, x2, y2))

    def box(self, x, y, w, h, color="#000000", width=0.2, dash=None):
        self.line(x, y, x + w, y, color, width, dash)
        self.line(x, y + h, x + w, y + h, color, width, dash)
        self.line(x, y, x, y + h, color, width, dash)
        self.line(x + w, y, x + w, y + h, color, width, dash)

    def fill(self, x, y, w, h, color):
        self.ops.append(("fill", x, y, w, h, color))

    def glyph(self, ch, x, y, size, color="#000000", strokes=None):
        """Character in a square box with top-left (x, y) and side `size`.

        strokes=None draws the whole character in one colour. Otherwise pass
        a list of (colour, [stroke indices]) pairs, drawn in order.
        """
        parts = [(color, None)] if strokes is None else [(c, tuple(i)) for c, i in strokes]
        self.ops.append(("glyph", ch, x, y, size, parts))

    def text(self, x, y, s, size=9.0, color="#000000", anchor="start", bold=False):
        """Latin text with its baseline at y."""
        if s:
            self.ops.append(("text", x, y, s, size, color, anchor, bold))

    def dot(self, cx, cy, r, color):
        self.ops.append(("dot", cx, cy, r, color))

    def poly(self, pts, color):
        self.ops.append(("poly", tuple(pts), color))

    def used_glyphs(self) -> dict[str, set]:
        """char -> set of stroke indices used singly; None in the set = whole."""
        need: dict[str, set] = {}
        for op in self.ops:
            if op[0] == "glyph":
                s = need.setdefault(op[1], set())
                for _c, idx in op[5]:
                    if idx is None:
                        s.add(None)
                    else:
                        s.update(idx)
        return need


def _line_order(key):
    color, width, dash = key
    return (0 if dash else 1, width)


def _rgb(hexcolor: str) -> tuple[float, float, float]:
    h = hexcolor.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _n(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ---------------------------------------------------------------- PDF

def to_pdf(pages: list[Page], glyphs, title: str = "", subject: str = "",
           creator: str = "JingweiPro") -> bytes:
    """glyphs.get(ch) -> list of SVG path strings (one per stroke) or None."""
    from reportlab.pdfgen import canvas
    from reportlab.pdfgen.canvas import FILL_NON_ZERO

    ensure_fonts()
    buf = io.BytesIO()
    first = pages[0]
    c = canvas.Canvas(buf, pagesize=(first.w * MM, first.h * MM),
                      pageCompression=1, invariant=1)
    c.setTitle(title or "JingweiPro")
    c.setSubject(subject)
    c.setCreator(creator)
    c.setAuthor(creator)

    need: dict[str, set] = {}
    for p in pages:
        for ch, idx in p.used_glyphs().items():
            need.setdefault(ch, set()).update(idx)

    # every stroke once, as a form that takes its colour from the caller
    box = (-300, -424, 1324, 1200)
    known: dict[str, int] = {}
    for ch in sorted(need):
        strokes = glyphs.get(ch)
        if not strokes:
            continue
        known[ch] = len(strokes)
        cp = f"{ord(ch):x}"
        whole = None in need[ch]
        for i, d in enumerate(strokes):
            if not whole and i not in need[ch]:
                continue
            c.beginForm(f"s{cp}_{i}", *box)
            path = c.beginPath()
            for seg in svgpath.parse(d):
                k = seg[0]
                if k == "M":
                    path.moveTo(seg[1], seg[2])
                elif k == "L":
                    path.lineTo(seg[1], seg[2])
                elif k == "C":
                    path.curveTo(*seg[1:])
                else:
                    path.close()
            c.drawPath(path, stroke=0, fill=1, fillMode=FILL_NON_ZERO)
            c.endForm()
        if whole:
            c.beginForm(f"g{cp}", *box)
            for i in range(len(strokes)):
                c.doForm(f"s{cp}_{i}")
            c.endForm()

    for p in pages:
        c.setPageSize((p.w * MM, p.h * MM))
        H = p.h
        c.setLineCap(0)
        for key in sorted(p.lines, key=_line_order):
            color, width, dash = key
            c.setStrokeColorRGB(*_rgb(color))
            c.setLineWidth(width * MM)
            if dash:
                c.setDash([v * MM for v in dash])
            else:
                c.setDash()
            path = c.beginPath()
            for x1, y1, x2, y2 in p.lines[key]:
                path.moveTo(x1 * MM, (H - y1) * MM)
                path.lineTo(x2 * MM, (H - y2) * MM)
            c.drawPath(path, stroke=1, fill=0)
        c.setDash()
        for op in p.ops:
            kind = op[0]
            if kind == "glyph":
                _k, ch, x, y, size, parts = op
                if ch not in known:
                    _pdf_missing(c, H, x, y, size)
                    continue
                cp = f"{ord(ch):x}"
                s = size / EM * MM
                c.saveState()
                c.transform(s, 0, 0, s, x * MM, (H - y - size) * MM + DESCENT * s)
                for color, idx in parts:
                    c.setFillColorRGB(*_rgb(color))
                    if idx is None:
                        c.doForm(f"g{cp}")
                    else:
                        for i in idx:
                            if 0 <= i < known[ch]:
                                c.doForm(f"s{cp}_{i}")
                c.restoreState()
            elif kind == "text":
                _k, x, y, s, size, color, anchor, bold = op
                c.setFont(FONT_BOLD if bold else FONT_REGULAR, size)
                c.setFillColorRGB(*_rgb(color))
                px, py = x * MM, (H - y) * MM
                if anchor == "middle":
                    c.drawCentredString(px, py, s)
                elif anchor == "end":
                    c.drawRightString(px, py, s)
                else:
                    c.drawString(px, py, s)
            elif kind == "fill":
                _k, x, y, w, h, color = op
                c.setFillColorRGB(*_rgb(color))
                c.rect(x * MM, (H - y - h) * MM, w * MM, h * MM, stroke=0, fill=1)
            elif kind == "dot":
                _k, cx, cy, r, color = op
                c.setFillColorRGB(*_rgb(color))
                c.circle(cx * MM, (H - cy) * MM, r * MM, stroke=0, fill=1)
            elif kind == "poly":
                _k, pts, color = op
                c.setFillColorRGB(*_rgb(color))
                path = c.beginPath()
                path.moveTo(pts[0][0] * MM, (H - pts[0][1]) * MM)
                for px, py in pts[1:]:
                    path.lineTo(px * MM, (H - py) * MM)
                path.close()
                c.drawPath(path, stroke=0, fill=1, fillMode=FILL_NON_ZERO)
        c.showPage()
    c.save()
    return buf.getvalue()


def _pdf_missing(c, H, x, y, size):
    """A character nobody has outlines for: a dotted box, so the gap shows."""
    c.saveState()
    c.setStrokeColorRGB(0.6, 0.6, 0.6)
    c.setLineWidth(0.25 * MM)
    c.setDash([0.6 * MM, 0.8 * MM])
    m = size * 0.2
    c.rect((x + m) * MM, (H - y - size + m) * MM, (size - 2 * m) * MM, (size - 2 * m) * MM,
           stroke=1, fill=0)
    c.restoreState()


# ---------------------------------------------------------------- SVG

def to_svg(page: Page, glyphs, prefix: str = "p") -> str:
    """One page as a standalone <svg>. `prefix` keeps ids apart when several
    pages sit in one HTML document."""
    out: list[str] = []
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(page.w)} {_n(page.h)}" '
               f'class="sheet" role="img">')
    need = page.used_glyphs()
    known: dict[str, int] = {}
    defs: list[str] = []
    for ch in sorted(need):
        strokes = glyphs.get(ch)
        if not strokes:
            continue
        known[ch] = len(strokes)
        cp = f"{ord(ch):x}"
        defs.append(f'<g id="{prefix}g{cp}">')
        for i, d in enumerate(strokes):
            defs.append(f'<path id="{prefix}s{cp}_{i}" d="{escape(d)}"/>')
        defs.append("</g>")
    if defs:
        out.append("<defs>" + "".join(defs) + "</defs>")
    out.append(f'<rect width="{_n(page.w)}" height="{_n(page.h)}" fill="#fff"/>')
    for key in sorted(page.lines, key=_line_order):
        color, width, dash = key
        d = "".join(f"M{_n(x1)} {_n(y1)}L{_n(x2)} {_n(y2)}" for x1, y1, x2, y2 in page.lines[key])
        da = f' stroke-dasharray="{" ".join(_n(v) for v in dash)}"' if dash else ""
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{_n(width)}"{da}/>')
    for op in page.ops:
        kind = op[0]
        if kind == "glyph":
            _k, ch, x, y, size, parts = op
            if ch not in known:
                m = size * 0.2
                out.append(f'<rect x="{_n(x + m)}" y="{_n(y + m)}" width="{_n(size - 2 * m)}" '
                           f'height="{_n(size - 2 * m)}" fill="none" stroke="#999" '
                           f'stroke-width="0.25" stroke-dasharray="0.6 0.8"/>')
                continue
            cp = f"{ord(ch):x}"
            s = size / EM
            out.append(f'<g transform="matrix({s:.5f} 0 0 {-s:.5f} {_n(x)} {_n(y + ASCENT * s)})">')
            for color, idx in parts:
                if idx is None:
                    out.append(f'<use href="#{prefix}g{cp}" fill="{color}"/>')
                else:
                    for i in idx:
                        if 0 <= i < known[ch]:
                            out.append(f'<use href="#{prefix}s{cp}_{i}" fill="{color}"/>')
            out.append("</g>")
        elif kind == "text":
            _k, x, y, s, size, color, anchor, bold = op
            a = "" if anchor == "start" else f' text-anchor="{anchor}"'
            w = ' font-weight="700"' if bold else ""
            out.append(f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(size * PT)}" '
                       f'fill="{color}"{a}{w}>{escape(s)}</text>')
        elif kind == "fill":
            _k, x, y, w, h, color = op
            out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" fill="{color}"/>')
        elif kind == "dot":
            _k, cx, cy, r, color = op
            out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{color}"/>')
        elif kind == "poly":
            _k, pts, color = op
            p = " ".join(f"{_n(px)},{_n(py)}" for px, py in pts)
            out.append(f'<polygon points="{p}" fill="{color}"/>')
    out.append("</svg>")
    return "".join(out)
