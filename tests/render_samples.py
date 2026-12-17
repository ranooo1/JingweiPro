"""Render one PDF and the first-page SVG per sheet type into out/ (for looking at)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from zitie import draw, resolve, sheets          # noqa: E402
from zitie.store import Store                    # noqa: E402

OUT = os.path.join(ROOT, "out")
os.makedirs(OUT, exist_ok=True)
store = Store()

SAMPLES = {
    "strokes": ("过 路 左 右 边", "char", {}),
    "strokes-strip": ("过 路 左 右 边 银行 朋友", "char", {"steps": "strip", "rows": 2, "trace": 3}),
    "trace": ("过 路 左 右 边", "char", {}),
    "trace-words": ("过马路 左边 右边 朋友 东西", "word", {"model": True, "trace": 3, "rows": 2}),
    "text": ("床前明月光，疑是地上霜。\n举头望明月，低头思故乡。", "char", {}),
    "dictation": ("过马路 左边 右边 朋友 东西 银行 学生 老师 你好 谢谢 再见", "word", {"answers": True}),
    "quiz": ("过马路 左边 右边 朋友 东西 银行 学生 老师", "word", {"answers": True}),
    "blank": ("", "char", {"pinyin_lines": True}),
}


def main(only=None):
    for name, (text, unit, extra) in SAMPLES.items():
        if only and name not in only:
            continue
        mode = name.split("-")[0]
        o = sheets.norm_opts(mode, dict(extra, title="", name_line=(mode != "blank")))
        if mode == "text":
            content = resolve.lines_for(text, o["meaning"], {}, store)
        else:
            content = resolve.items_for(text, mode, unit, o["meaning"], {}, store)
        pages = sheets.build(o, content, store)
        pdf = draw.to_pdf(pages, store, title=name)
        with open(os.path.join(OUT, name + ".pdf"), "wb") as f:
            f.write(pdf)
        svg = draw.to_svg(pages[0], store)
        with open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"{name:14s} pages {len(pages)}  pdf {len(pdf) / 1024:6.1f} KB  svg {len(svg) / 1024:6.1f} KB")
        if mode not in ("text", "blank"):
            for it in content[:12]:
                print("   ", it["t"], " ".join(it["p"]), "|", it["m"])


if __name__ == "__main__":
    main(sys.argv[1:])
