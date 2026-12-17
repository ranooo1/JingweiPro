"""HTTP server: the phone UI, the sheet API, the PDF.

Standard library only. In production nginx sits in front (static files,
gzip, slow clients) and this listens on 127.0.0.1; started directly it also
serves the web folder itself, which is how it runs on the Mac for testing.

  POST /api/sheet               spec -> {id, pages, name, items, svg:[...]}
  GET  /api/sheet/<id>/svg/<n>  one more page of the preview
  GET  /pdf/<id>/<name>.pdf     the PDF; the name is only for the share sheet
  GET  /api/books               school-book lists
  GET  /api/courses             course books: volumes, lessons, their characters
  POST /api/courses             {course, vol, no, items} -> the characters of one lesson
  GET/POST /api/profiles, DELETE /api/profiles/<id>   who is learning; no passwords
  GET/POST /api/lists, DELETE /api/lists/<id>    saved lists      } of the profile named
  GET/POST /api/fixes                            corrections      } by ?p=<id>
  GET  /api/info                version, credits, addresses
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sqlite3
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import __version__, courses, draw, pinyin as py, sheets
from .engine import CREDITS, PREVIEW_PAGES, Engine
from .printing import PrintError, Printing
from .store import Store

HERE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(os.path.dirname(HERE), "web")
MAX_BODY = 256 * 1024
MAX_PROFILES = 24

MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
    ".ico": "image/x-icon", ".json": "application/json", ".ttf": "font/ttf",
    ".woff2": "font/woff2", ".webmanifest": "application/manifest+json",
    ".txt": "text/plain; charset=utf-8",
}

class State:
    """What the household creates: stored sheets and saved lists."""

    def __init__(self, directory: str):
        os.makedirs(directory, exist_ok=True)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(os.path.join(directory, "state.sqlite"),
                                   check_same_thread=False)
        with self.lock, self.con:
            self.con.execute("PRAGMA journal_mode=WAL")
            self.con.execute("CREATE TABLE IF NOT EXISTS sheet("
                             "id TEXT PRIMARY KEY, spec TEXT NOT NULL, created REAL, used REAL)")
            self.con.execute("CREATE TABLE IF NOT EXISTS list("
                             "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, "
                             "text TEXT NOT NULL, updated REAL)")
            self.con.execute("CREATE TABLE IF NOT EXISTS fix("
                             "t TEXT PRIMARY KEY, p TEXT, m TEXT, updated REAL)")
            # Who is learning. Lists and corrections belong to a profile; "list" and "fix"
            # above are what the household saved before there were profiles: they went
            # to the first profile, once, and are left as they were.
            self.con.execute("CREATE TABLE IF NOT EXISTS profile("
                             "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created REAL)")
            self.con.execute("CREATE TABLE IF NOT EXISTS plist("
                             "id INTEGER PRIMARY KEY AUTOINCREMENT, profile INTEGER NOT NULL, "
                             "name TEXT NOT NULL, text TEXT NOT NULL, updated REAL, UNIQUE(profile, name))")
            self.con.execute("CREATE TABLE IF NOT EXISTS pfix("
                             "profile INTEGER NOT NULL, t TEXT NOT NULL, p TEXT, m TEXT, updated REAL, "
                             "PRIMARY KEY(profile, t))")
            if not self.con.execute("SELECT 1 FROM profile LIMIT 1").fetchone():
                self.con.execute("INSERT INTO profile(id, name, created) VALUES(1, '', ?)", (time.time(),))
                self.con.execute("INSERT INTO plist(profile, name, text, updated) "
                                 "SELECT 1, name, text, updated FROM list")
                self.con.execute("INSERT INTO pfix(profile, t, p, m, updated) "
                                 "SELECT 1, t, p, m, updated FROM fix")
            self.con.execute("CREATE TABLE IF NOT EXISTS lesson("
                             "course TEXT NOT NULL, vol INTEGER NOT NULL, no INTEGER NOT NULL, "
                             "items TEXT NOT NULL, updated REAL, PRIMARY KEY(course, vol, no))")

    def put_sheet(self, sid: str, spec_json: str):
        now = time.time()
        with self.lock, self.con:
            self.con.execute(
                "INSERT INTO sheet(id, spec, created, used) VALUES(?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET used = excluded.used", (sid, spec_json, now, now))
            # keep the newest 2000; a sheet is a few hundred bytes
            self.con.execute("DELETE FROM sheet WHERE id NOT IN "
                             "(SELECT id FROM sheet ORDER BY used DESC LIMIT 2000)")

    def get_sheet(self, sid: str):
        with self.lock:
            row = self.con.execute("SELECT spec FROM sheet WHERE id = ?", (sid,)).fetchone()
        return json.loads(row[0]) if row else None

    # ---------------------------------------------------------- profiles

    def profiles(self):
        with self.lock:
            rows = self.con.execute("SELECT id, name FROM profile ORDER BY id").fetchall()
        return [{"id": r[0], "name": r[1]} for r in rows]

    def profile(self, wanted) -> int:
        """The profile a request means; the first one when it names none that exists."""
        try:
            wanted = int(wanted)
        except (TypeError, ValueError):
            wanted = 0
        with self.lock:
            row = (self.con.execute("SELECT id FROM profile WHERE id = ?", (wanted,)).fetchone()
                   or self.con.execute("SELECT id FROM profile ORDER BY id LIMIT 1").fetchone())
        return row[0]

    def add_profile(self, name: str):
        with self.lock, self.con:
            if self.con.execute("SELECT count(*) FROM profile").fetchone()[0] >= MAX_PROFILES:
                return None
            return self.con.execute("INSERT INTO profile(name, created) VALUES(?,?)",
                                    (name, time.time())).lastrowid

    def rename_profile(self, pid: int, name: str):
        with self.lock, self.con:
            self.con.execute("UPDATE profile SET name = ? WHERE id = ?", (name, pid))

    def delete_profile(self, pid: int) -> bool:
        """With its lists and corrections. The last profile stays."""
        with self.lock, self.con:
            if self.con.execute("SELECT count(*) FROM profile").fetchone()[0] <= 1:
                return False
            self.con.execute("DELETE FROM plist WHERE profile = ?", (pid,))
            self.con.execute("DELETE FROM pfix WHERE profile = ?", (pid,))
            self.con.execute("DELETE FROM profile WHERE id = ?", (pid,))
        return True

    # ---------------------------------------------------------- lists, corrections

    def lists(self, pid: int):
        with self.lock:
            rows = self.con.execute("SELECT id, name, text, updated FROM plist WHERE profile = ? "
                                    "ORDER BY updated DESC", (pid,)).fetchall()
        return [{"id": r[0], "name": r[1], "text": r[2], "updated": r[3]} for r in rows]

    def save_list(self, pid: int, name: str, text: str):
        with self.lock, self.con:
            self.con.execute(
                "INSERT INTO plist(profile, name, text, updated) VALUES(?,?,?,?) "
                "ON CONFLICT(profile, name) DO UPDATE SET text = excluded.text, "
                "updated = excluded.updated", (pid, name, text, time.time()))

    def delete_list(self, pid: int, lid: int):
        with self.lock, self.con:
            self.con.execute("DELETE FROM plist WHERE id = ? AND profile = ?", (lid, pid))

    def lessons(self) -> dict:
        """The characters of course-book lessons, as typed in at home."""
        with self.lock:
            rows = self.con.execute("SELECT course, vol, no, items FROM lesson").fetchall()
        return {(c, v, n): items for c, v, n, items in rows}

    def set_lesson(self, course: str, vol: int, no: int, items: str):
        with self.lock, self.con:
            if not items:                                    # back to what came with the app
                self.con.execute("DELETE FROM lesson WHERE course = ? AND vol = ? AND no = ?",
                                 (course, vol, no))
            else:
                self.con.execute(
                    "INSERT INTO lesson(course, vol, no, items, updated) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(course, vol, no) DO UPDATE SET items = excluded.items, "
                    "updated = excluded.updated", (course, vol, no, items, time.time()))

    def fixes(self, pid: int) -> dict:
        """Readings and meanings this profile corrected."""
        with self.lock:
            rows = self.con.execute("SELECT t, p, m FROM pfix WHERE profile = ? ORDER BY updated",
                                    (pid,)).fetchall()
        out = {}
        for t, p, m in rows:
            e = {}
            if p:
                e["p"] = p
            if m is not None:
                e["m"] = m
            out[t] = e
        return out

    def set_fix(self, pid: int, t: str, p: str | None, m: str | None):
        with self.lock, self.con:
            if not p and m is None:
                self.con.execute("DELETE FROM pfix WHERE profile = ? AND t = ?", (pid, t))
            else:
                self.con.execute(
                    "INSERT INTO pfix(profile, t, p, m, updated) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(profile, t) DO UPDATE SET p = excluded.p, m = excluded.m, "
                    "updated = excluded.updated", (pid, t, p or None, m, time.time()))
            self.con.execute("DELETE FROM pfix WHERE profile = ? AND t NOT IN (SELECT t FROM pfix "
                             "WHERE profile = ? ORDER BY updated DESC LIMIT 5000)", (pid, pid))


def lan_addresses() -> list[str]:
    out: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))          # no packet is sent
        out.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "JingweiPro/" + __version__
    protocol_version = "HTTP/1.1"
    timeout = 30
    engine: Engine
    state: State
    store: Store
    serve_static = True
    public_port = 0
    printing: Printing | None = None

    def log_message(self, fmt, *args):                     # quiet, journald-friendly
        if self.server.verbose:                            # type: ignore[attr-defined]
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # ------------------------------------------------------------ replies

    def send_bytes(self, body: bytes, ctype: str, status: int = 200, headers: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, obj, status: int = 200):
        self.send_bytes(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                        "application/json; charset=utf-8", status, {"Cache-Control": "no-store"})

    def fail(self, status: int, message: str):
        self.send_json({"error": message}, status)

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BODY:
            return None
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    # ------------------------------------------------------------ routing

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self.route_get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:                                   # noqa: BLE001
            traceback.print_exc()
            try:
                self.fail(500, "internal error")
            except OSError:
                pass

    def do_POST(self):
        try:
            self.route_post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:                                   # noqa: BLE001
            traceback.print_exc()
            try:
                self.fail(500, "internal error")
            except OSError:
                pass

    def who(self, body: dict | None = None) -> int:
        """The profile this request is for: ?p=3, or "p" in the body."""
        q = parse_qs(urlsplit(self.path).query).get("p", [""])[0]
        return self.state.profile(q or (body or {}).get("p"))

    def do_DELETE(self):
        try:
            path = urlsplit(self.path).path
            m = re.fullmatch(r"/api/profiles/(\d+)", path)
            if m:
                if not self.state.delete_profile(int(m.group(1))):
                    return self.fail(409, "the last profile stays")
                return self.send_json({"ok": True, "profiles": self.state.profiles()})
            m = re.fullmatch(r"/api/lists/(\d+)", path)
            if not m:
                return self.fail(404, "not found")
            pid = self.who()
            self.state.delete_list(pid, int(m.group(1)))
            self.send_json({"ok": True, "lists": self.state.lists(pid)})
        except Exception:                                   # noqa: BLE001
            traceback.print_exc()
            self.fail(500, "internal error")

    def route_get(self):
        path = unquote(urlsplit(self.path).path)
        m = re.fullmatch(r"/pdf/([0-9a-f]{14})/[^/]*\.pdf", path)
        if m:
            return self.get_pdf(m.group(1), "dl=1" in urlsplit(self.path).query.split("&"))
        m = re.fullmatch(r"/api/sheet/([0-9a-f]{14})/svg/(\d{1,3})", path)
        if m:
            return self.get_svg(m.group(1), int(m.group(2)))
        m = re.fullmatch(r"/api/sheet/([0-9a-f]{14})", path)
        if m:
            spec = self.state.get_sheet(m.group(1))
            return self.send_json({"spec": spec}) if spec else self.fail(404, "unknown sheet")
        if path == "/api/books":
            return self.send_json({"books": self.store.books()})
        if path == "/api/profiles":
            return self.send_json({"profiles": self.state.profiles()})
        if path == "/api/lists":
            return self.send_json({"lists": self.state.lists(self.who())})
        if path == "/api/courses":
            return self.send_json({"courses": courses.view(self.state.lessons())})
        if path == "/api/fixes":
            return self.send_json({"fixes": self.state.fixes(self.who())})
        if path == "/api/printers":
            found, default = self.printing.printers() if self.printing else ([], "")
            return self.send_json({"printers": found, "default": default})
        m = re.fullmatch(r"/api/print/([A-Za-z0-9_.\-]{1,140})", path)
        if m:
            if not self.printing:
                return self.fail(404, "printing is off")
            try:
                return self.send_json(self.printing.job(m.group(1)))
            except PrintError as e:
                return self.fail(404, e.code)
        if path == "/api/info":
            meta = self.store.meta()
            return self.send_json({
                "version": __version__, "addresses": lan_addresses(),
                "port": self.public_port or self.server.server_address[1],
                "host": socket.gethostname(), "credits": self.credits(meta.get("credits", "")),
                "built": meta.get("built", "")})
        if path == "/healthz":
            return self.send_bytes(b"ok\n", "text/plain; charset=utf-8")
        if path.startswith("/api/"):
            return self.fail(404, "not found")
        if self.serve_static:
            return self.get_static(path)
        self.fail(404, "not found")

    def route_post(self):
        path = urlsplit(self.path).path
        body = self.read_json()
        if body is None:
            return self.fail(400, "bad request")
        if path == "/api/sheet":
            res = self.engine.make(self.engine.canonical(body))
            pages = res["pages"]
            return self.send_json({
                "id": res["id"], "pages": len(pages), "truncated": res["truncated"],
                "name": res["name"], "items": res["items"],
                "pdf": f"/pdf/{res['id']}/{quote(res['name'])}.pdf",
                "svg": [draw.to_svg(p, self.store, prefix=f"p{i}")
                        for i, p in enumerate(pages[:PREVIEW_PAGES])],
            })
        if path == "/api/lists":
            name = str(body.get("name") or "").strip()[:60]
            text = str(body.get("text") or "").strip()[:6000]
            if not name or not text:
                return self.fail(400, "name and text are required")
            pid = self.who(body)
            self.state.save_list(pid, name, text)
            return self.send_json({"ok": True, "lists": self.state.lists(pid)})
        if path == "/api/profiles":
            name = " ".join(str(body.get("name") or "").split())[:24]
            if "id" in body:                                   # a new name for one that exists
                try:
                    pid = int(body["id"])
                except (TypeError, ValueError):
                    return self.fail(400, "id is a number")
                if self.state.profile(pid) != pid:
                    return self.fail(404, "unknown profile")
                self.state.rename_profile(pid, name)
            else:
                if not name:
                    return self.fail(400, "a name is required")
                pid = self.state.add_profile(name)
                if pid is None:
                    return self.fail(409, "too many profiles")
            return self.send_json({"ok": True, "id": pid, "profiles": self.state.profiles()})
        if path == "/api/courses":
            course = str(body.get("course") or "")
            try:
                vol, no = int(body.get("vol")), int(body.get("no"))
            except (TypeError, ValueError):
                return self.fail(400, "vol and no are numbers")
            if not courses.has(course, vol, no):
                return self.fail(404, "unknown lesson")
            self.state.set_lesson(course, vol, no, courses.clean(body.get("items")))
            return self.send_json({"ok": True, "courses": courses.view(self.state.lessons())})
        if path == "/api/print":
            return self.post_print(body)
        if path == "/api/fixes":
            t = str(body.get("t") or "").strip()
            if not t or len(t) > 24 or not all(sheets.is_han(ch) for ch in t):
                return self.fail(400, "t must be Chinese characters")
            p = body.get("p")
            m = body.get("m")
            p = py.normalise_user(p)[:120] if isinstance(p, str) and p.strip() else None
            m = m.strip()[:120] if isinstance(m, str) else None
            pid = self.who()                    # ?p= only: "p" in this body is the pinyin
            self.state.set_fix(pid, t, p, m)
            return self.send_json({"ok": True, "fixes": self.state.fixes(pid)})
        self.fail(404, "not found")

    # ------------------------------------------------------------ handlers

    @staticmethod
    def credits(built: str) -> str:
        """The sources named when the data was built, and the course books beside them."""
        try:
            found = json.loads(built or "[]")
        except ValueError:
            found = []
        return json.dumps(found + CREDITS + courses.credits(), ensure_ascii=False)

    def post_print(self, body: dict):
        if not self.printing:
            return self.fail(404, "printing is off")
        sid = str(body.get("id") or "")
        res = self.engine.by_id(sid) if re.fullmatch(r"[0-9a-f]{14}", sid) else None
        if not res:
            return self.fail(404, "unknown sheet")
        if res["spec"]["mode"] != "blank" and not res["items"]:
            return self.fail(400, "empty")
        try:
            copies = int(body.get("copies") or 1)
        except (TypeError, ValueError):
            copies = 1
        data = draw.to_pdf(res["pages"], self.store, title=res["title"],
                           subject="Chinese handwriting practice", creator="JingweiPro")
        try:
            done = self.printing.submit(data, len(res["pages"]), str(body.get("printer") or ""),
                                        res["name"], copies, bool(body.get("duplex")))
        except PrintError as e:
            if e.detail:
                sys.stderr.write("print failed: %s\n" % e.detail)
            status = {"busy": 429, "failed": 502}.get(e.code, 400)
            return self.fail(status, e.code)
        self.send_json(dict(done, ok=True))

    def get_pdf(self, sid: str, download: bool = False):
        res = self.engine.by_id(sid)
        if not res:
            return self.fail(404, "unknown sheet")
        etag = f'"{sid}-{__version__}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        data = draw.to_pdf(res["pages"], self.store, title=res["title"],
                           subject="Chinese handwriting practice", creator="JingweiPro")
        self.send_bytes(data, "application/pdf", headers={
            "Content-Disposition": f'{"attachment" if download else "inline"}; '
                                   f'filename="{res["name"]}.pdf"',
            "Cache-Control": "private, max-age=300", "ETag": etag})

    def get_svg(self, sid: str, n: int):
        res = self.engine.by_id(sid)
        if not res or not (0 <= n < len(res["pages"])):
            return self.fail(404, "unknown page")
        svg = draw.to_svg(res["pages"][n], self.store, prefix=f"p{n}")
        self.send_bytes(svg.encode("utf-8"), "image/svg+xml",
                        headers={"Cache-Control": "private, max-age=300"})

    def get_static(self, path: str):
        if path in ("", "/"):
            path = "/index.html"
        if path.startswith("/fonts/"):
            root, rel = draw.FONT_DIR, path[len("/fonts/"):]
        else:
            root, rel = WEB_DIR, path.lstrip("/")
        full = os.path.normpath(os.path.join(root, rel))
        if not full.startswith(os.path.normpath(root) + os.sep) or not os.path.isfile(full):
            return self.fail(404, "not found")
        ext = os.path.splitext(full)[1].lower()
        with open(full, "rb") as f:
            body = f.read()
        cache = "no-cache" if ext in (".html", ".js", ".css") else "public, max-age=86400"
        self.send_bytes(body, MIME.get(ext, "application/octet-stream"),
                        headers={"Cache-Control": cache})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    verbose = False


def make_server(host: str, port: int, db: str | None = None, state_dir: str | None = None,
                serve_static: bool = True, public_port: int = 0, verbose: bool = False,
                printing: Printing | None = None) -> Server:
    store = Store(db)
    state = State(state_dir or os.environ.get("ZITIE_STATE")
                  or os.path.join(os.path.dirname(HERE), "state"))
    draw.ensure_fonts()
    Handler.store = store
    Handler.state = state
    Handler.engine = Engine(store, state)
    Handler.serve_static = serve_static
    Handler.public_port = public_port
    Handler.printing = printing
    srv = Server((host, port), Handler)
    srv.verbose = verbose
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="JingweiPro - practice sheets for Chinese characters")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8889)
    ap.add_argument("--db", default=None)
    ap.add_argument("--state", default=None)
    ap.add_argument("--public-port", type=int, default=0,
                    help="port the outside sees (nginx), for the address shown in the app")
    ap.add_argument("--no-static", action="store_true", help="API only (nginx serves the rest)")
    ap.add_argument("--print", dest="printing", action="store_true",
                    help="offer the printers this machine knows (CUPS)")
    ap.add_argument("--lp-dir", default=None,
                    help="directory with lp, lpstat and ipptool, instead of the system's")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    srv = make_server(a.host, a.port, a.db, a.state, not a.no_static, a.public_port, a.verbose,
                      Printing(a.lp_dir) if a.printing else None)
    print(f"JingweiPro {__version__} on http://{a.host}:{a.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
