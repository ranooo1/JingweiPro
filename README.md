# JingweiPro

Practice sheets for learners of Chinese (字帖), made on the phone, printed on A4.

Type or paste characters, pick a kind of sheet, tap **PDF**. Pinyin and a short
meaning are filled in for you; every character is drawn stroke by stroke.

**Online:** https://ranooo1.github.io/JingweiPro/ — runs entirely in your
browser, nothing is uploaded.

<img src="docs/phone.jpg" alt="JingweiPro on a phone: characters typed in, the stroke-order sheet below" width="300">

| Sheet | What it is |
|---|---|
| 笔 Stroke order (笔顺帖) | the character in black, then one cell per stroke: earlier strokes grey, the new one red, a dot where it starts; then grey copies to trace and empty cells |
| 描 Tracing (描字帖) | rows of grey characters or whole words to write over |
| 句 Sentences | a text with pinyin above it, a grey row to trace and empty rows to copy |
| 写 Dictation | pinyin and meaning are given, the characters are written |
| 读 Reading | the characters are given, pinyin and meaning are written |
| 格 Blank | empty grid paper |

Grids: 田字格, 米字格, plain, 回宫格, 九宫格. Lines in red, green or black; cell size
from 9 to 31 mm; three grey tones for printers that run pale or heavy. Meanings
in English or German. Tapping a character under the input field corrects its
reading or meaning. Lists can be saved under a name. The interface speaks
English, German and Chinese.

## Several learners

The name in the top right corner is a profile: who is learning. Each profile
has its own saved lists, its own corrections and its own settings (kind of
sheet, grid, sizes, language). Profiles have no password; they keep things
apart, they do not protect them.

## Two ways to run it

| | Online | On a Raspberry Pi at home |
|---|---|---|
| Where sheets are made | in the browser (Python compiled to WebAssembly) | on the Pi |
| Profiles, lists, corrections | kept in that browser | kept on the Pi, shared by every phone in the house |
| Printing | save the PDF, print from the phone | also straight to the Pi's printer |
| Course books | no | yes, your own |
| Needs | a browser from 2023 or later | a Pi (or any Debian machine) with nginx |

### On a Raspberry Pi

```bash
deploy/deploy.sh pi@raspberrypi.local
```

The script copies the app to `/opt/zitie`, installs `python3-pypinyin` if it is
missing (it expects `python3-reportlab` and nginx to be there), and sets up:

- `zitie.service` — the Python server on `127.0.0.1:8889`, as an unprivileged
  dynamic user, with `--print`. What the household saved lives in
  `/var/lib/zitie` and is never touched by a deploy.
- an nginx site on port **8888** that serves the static files and passes
  `/api/` and `/pdf/` on.

Then open `http://<the Pi>:8888` on a phone in the same network. Printing uses
the printers CUPS knows on the Pi: A4, at true size (a 17 mm cell is 17 mm on
paper), one- or two-sided, up to 10 copies and 120 pages per job.

Logs: `journalctl -u zitie`. Removing it: disable the service, delete
`/etc/nginx/sites-enabled/zitie`, `/opt/zitie` and `/var/lib/zitie`.

The Pi version has no login and speaks plain HTTP: it is meant for a home
network. Anyone in it can make sheets, change saved lists and print.

### Course books (Pi only)

With a course file, *Textbook* next to the input field offers the lessons of the
books you learn from. `zitie/courses.example.json` shows the form; put yours at
`zitie/courses.json`. A lesson can come with its characters, or empty: **+**
next to a lesson opens a field, the new characters are typed in once from the
book, and from then on every phone has them. Typed without anything in between
(`生刀这笔`) every character stands alone; with spaces or commas (`学生 刀`) a
word stays a word.

No course file is part of this repository: the lesson lists of textbooks are
not open data.

## Building it

Python 3.13 is what it is tested with.

```bash
python3 -m venv .venv && .venv/bin/pip install reportlab pypinyin fonttools
```

```bash
tools/fetch_data.sh
```

```bash
.venv/bin/python -I tools/build_data.py
```

```bash
.venv/bin/python serve.py --port 8889
```

`fetch_data.sh` downloads about 115 MB of open data into `vendor-data/`;
`build_data.py` turns it into `data/zitie.sqlite` (117 MB). Neither is in git.

Tests: `.venv/bin/python -m unittest discover -s tests`. They print to
`tests/fakecups/`, three small scripts that stand in for `lp`, `lpstat` and
`ipptool`, so no test reaches a real printer.

### The online version

```bash
tools/fetch_web.sh
```

```bash
.venv/bin/python tools/build_site.py
```

`fetch_web.sh` fetches Pyodide and the wheels of reportlab and pypinyin into
`vendor-web/`; `build_site.py` writes `site/`: the same page, the same engine,
and the data cut into one small file per character (about 23,000 files, 85 MB).
Any static web server can serve that folder. This repository's `gh-pages`
branch is a copy of it.

## How it works

- `zitie/sheets.py` lays a sheet out once, as drawing operations on A4 pages.
- `zitie/draw.py` turns those pages into a PDF (reportlab) and into the SVG
  preview the phone shows — the same layout, so the preview is the print.
- Every Chinese character is drawn as a vector outline, stroke by stroke. No
  Chinese font is embedded, so files stay small (a sheet is 50–120 KB).
- `zitie/resolve.py` finds the reading (pypinyin reads in context, the
  dictionary supplies neutral tones) and a short meaning.
- `zitie/engine.py` turns a small JSON description of a sheet into pages. Its
  hash is the sheet's address.
- `zitie/app.py` is the server for the Pi: Python standard library only, state
  in SQLite. `zitie/printing.py` talks to CUPS through its own tools.
- `zitie/browser.py` and `zitie/webstore.py` are the same engine for the online
  version: `web/worker.js` runs it in a web worker with Pyodide, `web/local.js`
  answers the page's requests from there and from `localStorage`.
- `web/` is the interface: plain HTML, CSS and JavaScript, no build step.

The package, the service and the paths are called `zitie` (字帖, a copybook):
that is what the program makes.

## Data and licences

The program is under the MIT License (`LICENSE`). What it draws and reads comes
from these projects, each under its own licence:

| What | From | Licence |
|---|---|---|
| Stroke order, simplified and traditional | [AnimCJK](https://github.com/parsimonhi/animCJK) | Arphic Public License (graphics), LGPL (dictionary files) |
| Stroke order for characters AnimCJK lacks, radical strokes | [Hanzi Writer Data](https://github.com/chanind/hanzi-writer-data) / [Make Me a Hanzi](https://github.com/skishore/makemeahanzi) | Arphic Public License, LGPL |
| Outlines for punctuation and for characters without stroke data | AR PL UKai | Arphic Public License |
| English meanings, readings | [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cc-cedict) | CC BY-SA 4.0 |
| German meanings | [HanDeDict](https://handedict.zydeo.net/) | CC BY-SA 3.0 |
| Readings in context | [pypinyin](https://github.com/mozillazg/python-pinyin) | MIT |
| Pinyin and Latin text | [Andika](https://software.sil.org/andika/), subset, renamed "Zitie Latin" (`zitie/fonts/`) | SIL OFL 1.1 |
| PDF | [ReportLab](https://www.reportlab.com/opensource/) | BSD |
| Python in the browser | [Pyodide](https://pyodide.org) | MPL 2.0 |

The characters in `web/logo.svg` and the icons are outlines from the Arphic
data and stay under the Arphic Public License. The licence texts are in
`licenses/` and `zitie/fonts/OFL.txt`; the online version carries them at
`licenses/README.txt`. The same list is in the app under *Sources*.

## Limits worth knowing

- **Readings are a best guess.** A character with several readings is read from
  its context; a single character on its own gets its most common reading. 得 in
  我得去 comes out as dé, not děi. That is what the correction dialog is for.
- 10,261 characters have stroke order (8,574 from AnimCJK, 1,687 from Hanzi
  Writer). About 11,400 rarer ones have an outline but no stroke order — the app
  says so in its status line and prints the whole character instead.
- **There are no word lists per school year or textbook.** No open list exists.
  `ZITIE_SCHOOL=1 tools/fetch_data.sh` adds hobby compilations of the mainland
  primary-school books for a copy at home; they carry no licence, are unchecked,
  and never go into the online version.
- Online, the first visit loads about 16 MB before the first sheet appears;
  after that the browser has it. Profiles and lists stay in that one browser
  and go when its site data is cleared.
- A sheet saved with *Save PDF* lands in the browser's downloads; printing or
  sharing it starts from there.
