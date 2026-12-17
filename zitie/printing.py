"""Send a sheet to a printer the Pi knows, and say what became of it.

Everything goes through CUPS' own command line tools (lp, lpstat, ipptool), so
the app needs no printer driver and no rights beyond those of any local user.
Printing is off unless the server is started with --print.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
JOB_TEST = os.path.join(HERE, "ipp", "job.test")
NAME_OK = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_.\-]{0,126}")
JOB_OK = re.compile(r"([A-Za-z0-9_.][A-Za-z0-9_.\-]{0,126})-(\d{1,9})")
MAX_COPIES = 10
MAX_SHEETS = 120            # pages x copies in one job
MIN_GAP = 3.0               # seconds between two jobs: a double tap is one print


class PrintError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


class Printing:
    def __init__(self, tool_dir: str | None = None):
        self.dir = tool_dir
        self.lock = threading.Lock()
        self._list: tuple[float, list[dict], str] = (0.0, [], "")
        self._attrs: dict[str, tuple[float, dict]] = {}
        self._last_job = 0.0

    # ------------------------------------------------------------ tools

    def tool(self, name: str) -> str | None:
        if self.dir:
            p = os.path.join(self.dir, name)
            return p if os.access(p, os.X_OK) else None
        return shutil.which(name) or next(
            (p for p in (f"/usr/bin/{name}", f"/usr/sbin/{name}") if os.access(p, os.X_OK)), None)

    def run(self, name: str, args: list[str], data: bytes | None = None,
            timeout: float = 12) -> tuple[int, str, str]:
        exe = self.tool(name)
        if not exe:
            return 127, "", f"{name} is not installed"
        env = dict(os.environ, LC_ALL="C", LANG="C")
        try:
            r = subprocess.run([exe, *args], input=data, capture_output=True, timeout=timeout,
                               env=env, stdin=None if data is not None else subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return 124, "", f"{name} timed out"
        except OSError as e:
            return 126, "", str(e)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    @staticmethod
    def _ipp(out: str) -> dict[str, str]:
        """'name (type) = value' lines of ipptool -tv, first value of each name."""
        got: dict[str, str] = {}
        for m in re.finditer(r"^\s*([a-z][a-z0-9\-]*) \([^)]*\) = (.*)$", out, re.M):
            got.setdefault(m.group(1), m.group(2).strip())
        return got

    # ------------------------------------------------------------ printers

    def _attributes(self, name: str) -> dict:
        hit = self._attrs.get(name)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        info = {"label": name.replace("_", " "), "duplex": False}
        code, out, _ = self.run("ipptool", ["-tv", f"ipp://localhost/printers/{name}",
                                            "get-printer-attributes.test"], timeout=8)
        a = self._ipp(out) if code != 127 else {}
        # ipptool exits 1 when a printer lists an attribute twice; what it printed is still right
        if "printer-make-and-model" in a or "sides-supported" in a:
            model = a.get("printer-make-and-model", "").split(",")[0].strip()
            if model and model.lower() not in ("unknown", "local raw printer"):
                info["label"] = model.replace(" series", "")
            info["duplex"] = "two-sided-long-edge" in a.get("sides-supported", "")
        self._attrs[name] = (time.time(), info)
        return info

    def printers(self) -> tuple[list[dict], str]:
        """(printers, name of the default one). Cached for a few seconds."""
        with self.lock:
            if time.time() - self._list[0] < 15:
                return self._list[1], self._list[2]
        code, out, _ = self.run("lpstat", ["-e"])
        names = [ln.strip() for ln in out.splitlines()] if code == 0 else []
        names = [n for n in names if NAME_OK.fullmatch(n)][:8]
        _, d, _ = self.run("lpstat", ["-d"])
        m = re.search(r"destination:\s*(\S+)", d)
        default = m.group(1) if m and m.group(1) in names else (names[0] if names else "")
        _, st, _ = self.run("lpstat", ["-p"])
        states = {}
        for m in re.finditer(r"^printer (\S+) (is idle|now printing|disabled)", st, re.M):
            states[m.group(1)] = {"is idle": "idle", "now printing": "printing",
                                  "disabled": "stopped"}[m.group(2)]
        found = []
        for n in names:
            a = self._attributes(n)
            found.append({"name": n, "label": a["label"], "duplex": a["duplex"],
                          "state": states.get(n, "idle")})
        with self.lock:
            self._list = (time.time(), found, default)
        return found, default

    # ------------------------------------------------------------ jobs

    def submit(self, pdf: bytes, pages: int, printer: str, title: str, copies: int,
               duplex: bool) -> dict:
        found, default = self.printers()
        printer = printer or default
        hit = next((p for p in found if p["name"] == printer), None)
        if not hit:
            raise PrintError("no-printer")
        copies = max(1, min(MAX_COPIES, int(copies)))
        if pages * copies > MAX_SHEETS:
            raise PrintError("too-many")
        with self.lock:
            if time.time() - self._last_job < MIN_GAP:
                raise PrintError("busy")
            self._last_job = time.time()
        title = re.sub(r"[^A-Za-z0-9 _.\-]", "", title)[:80] or "Zitie"
        args = ["-d", printer, "-n", str(copies), "-t", title,
                "-o", "media=A4",
                "-o", "print-scaling=none",            # a 17 mm cell stays 17 mm
                "-o", "sides=" + ("two-sided-long-edge" if duplex and hit["duplex"] else "one-sided")]
        if copies > 1:
            args += ["-o", "collate=true"]
        code, out, err = self.run("lp", args, data=pdf, timeout=25)
        m = re.search(r"request id is (\S+)", out)
        if code != 0 or not m or not JOB_OK.fullmatch(m.group(1)):
            with self.lock:
                self._last_job = 0.0                   # a failed try must not block the next
            raise PrintError("failed", (err or out).strip()[:300])
        return {"job": m.group(1), "printer": hit["label"], "pages": pages, "copies": copies}

    def job(self, job: str) -> dict:
        """{"state": pending | processing | completed | canceled | aborted | stopped | unknown,
            "waiting": the printer cannot be reached right now}"""
        m = JOB_OK.fullmatch(job)
        found, _ = self.printers()
        if not m or not any(p["name"] == m.group(1) for p in found):
            raise PrintError("no-job")
        name, num = m.group(1), m.group(2)
        code, out, _ = self.run("ipptool", ["-tv", "-d", f"jobid={num}",
                                            f"ipp://localhost/printers/{name}", JOB_TEST], timeout=8)
        a = self._ipp(out) if code != 127 else {}
        if "job-state" in a:
            state = a.get("job-state", "unknown").replace("pending-held", "pending") \
                     .replace("processing-stopped", "stopped")
            text = " ".join(a.get(k, "") for k in ("job-state-reasons", "job-printer-state-reasons",
                                                   "job-printer-state-message")).lower()
            waiting = state in ("pending", "processing", "stopped") and any(
                w in text for w in ("connecting-to-device", "offline", "unreachable",
                                    "waiting for printer", "not responding", "paused"))
            return {"state": state, "waiting": waiting}
        if code != 127:                                # ipptool is there and knows no such job
            return {"state": "unknown", "waiting": False}
        # without ipptool: still in the queue, or gone from it
        code, out, _ = self.run("lpstat", ["-W", "not-completed", "-o"])
        if code != 0:
            return {"state": "unknown", "waiting": False}
        queued = {ln.split()[0] for ln in out.splitlines() if ln.strip()}
        return {"state": "processing" if job in queued else "completed", "waiting": False}
