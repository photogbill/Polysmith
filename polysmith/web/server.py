"""The window (section 10 of the plan): a local web page served by the service, opened by polysmith.bat.

    python -m polysmith window [--no-open] [--port N]

It listens on this computer only (127.0.0.1), on the first free port from 8770 (or the one the settings name, "window":
{"port": N}), and writes where it is to local\\run\\window.json. Every button calls the same operations the connector
calls (ops.handle), so a person and an assistant see the same state; the page has no logic of its own. Standard library
only: no web framework.

    GET  /                      the page (static/index.html)
    GET  /static/...            the page's files (three.js is vendored under static/vendor/three, MIT)
    GET  /api/ops               every operation with its exact input (ops.search, the connector's polysmith_search)
    GET  /api/op?name=..&input={json}   one read operation (a change goes through POST /api/call)
    GET  /api/status            ops "status"
    GET  /api/assets            ops "asset.list"
    GET  /api/asset?id=...      ops "asset.get"
    GET  /api/look?asset=&view=&shading=&stage=   ops "look" (a picture; Blender makes it if missing)
    GET  /api/runs              the newest run folders under logs\\runs
    GET  /api/run?id=...        one run: command.json, result.json, the end of output.log
    GET  /api/doc?name=...      a page of the guide: README.md or a page in docs\\ (read as written)
    GET  /file?path=work/...    a file under work\\, logs\\runs\\ or local\\run\\connect_test\\ (models, pictures)
    POST /api/call              {"op", "input", "dry_run"}: any operation, signed as the window's person
    POST /api/upload            a file from the browser (header X-Filename), kept in local\\uploads\\; answers its path,
                                which any operation then takes like a path typed in
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import socket
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .. import log, paths, settings

STATIC = Path(__file__).with_name("static")
FIRST_PORT = 8770
UPLOAD_MAX = 2 * 2**30
GUIDE = ["README.md", "docs/START_PICTURE.md", "docs/START_MODEL.md", "docs/WORKFLOWS.md", "docs/WINDOW.md",
         "docs/COMFYUI.md", "docs/CONNECTOR.md", "docs/THINGS.md", "docs/HEAD.md", "docs/HAIR.md", "docs/BODY.md",
         "docs/MARKS.md", "docs/GATE.md", "docs/MAC.md", "THIRD_PARTY_NOTICES.md"]
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("model/gltf-binary", ".glb")

_loaded = False


def _load_ops():
    """ops.py, and the window's own operations (polysmith/web/ops_window.py) registered into it."""
    global _loaded
    from .. import ops
    if not _loaded:
        try:
            from . import ops_window  # noqa: F401  (registers asset.stage, gate.runs, comfy.connect ...)
        except Exception:  # noqa: BLE001 - the window still runs on the operations ops.py has
            log.get("window").exception("the window's operations did not load")
        _loaded = True
    return ops


def _who() -> str:
    return str((settings.load().get("window") or {}).get("who") or "a person, in the window")


def _runs(n: int = 80) -> list[dict]:
    base = paths.logs() / "runs"
    if not base.is_dir():
        return []
    out = []
    for d in sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)[:n]:
        r = {"id": d.name}
        try:
            res = json.loads((d / "result.json").read_text(encoding="utf-8"))
            r.update({"ok": res.get("ok"), "seconds": res.get("seconds"), "status": res.get("status"),
                      "finished": res.get("finished")})
        except (OSError, ValueError):
            r["ok"] = None
        try:
            cmd = json.loads((d / "command.json").read_text(encoding="utf-8"))
            r.update({"name": cmd.get("name"), "who": cmd.get("who"), "started": cmd.get("started")})
        except (OSError, ValueError):
            pass
        out.append(r)
    return out


def _run(rid: str) -> dict:
    d = paths.logs() / "runs" / Path(rid).name
    if not d.is_dir():
        return {"error": f"no run {rid}"}
    out = {"id": d.name, "folder": f"logs/runs/{d.name}"}
    for f in ("command.json", "result.json"):
        try:
            out[f.split(".")[0]] = json.loads((d / f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    try:
        text = (d / "output.log").read_text(encoding="utf-8", errors="replace")
        out["output_tail"] = text[-16000:]
    except OSError:
        out["output_tail"] = ""
    out["files"] = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())[:200]
    return out


def _safe_file(rel: str) -> Path | None:
    p = (paths.root() / rel).resolve()
    for allowed in (paths.work().resolve(), (paths.logs() / "runs").resolve(),
                    (paths.local() / "run" / "connect_test").resolve(), (paths.local() / "uploads").resolve()):
        if allowed == p or allowed in p.parents:
            return p if p.is_file() else None
    return None


def _doc(name: str) -> dict:
    name = name.replace("\\", "/")
    if name not in GUIDE:
        return {"error": f"no page {name}", "pages": GUIDE}
    p = paths.root() / name
    return {"name": name, "pages": [g for g in GUIDE if (paths.root() / g).is_file()],
            "text": p.read_text(encoding="utf-8", errors="replace") if p.is_file() else f"({name} is not written yet)"}


class Handler(BaseHTTPRequestHandler):
    server_version = "Polysmith"

    def log_message(self, fmt, *args):            # into the day's log, not the console
        log.get("window").info("%s %s", self.address_string(), fmt % args)

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, default=str).encode("utf-8"))

    def _op(self, op: str, inp: dict, who: str = "", dry: bool = False) -> dict:
        return _load_ops().handle({"op": op, "input": inp, "who": who, "dry_run": dry})

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path.startswith("/static/"):
                p = (STATIC / unquote(u.path[len("/static/"):])).resolve()
                if STATIC.resolve() not in p.parents or not p.is_file():
                    return self._send(404, b"not found", "text/plain")
                return self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            if u.path == "/api/ops":
                return self._json(_load_ops().search(q.get("q", "")))
            if u.path == "/api/op":
                ops = _load_ops()
                name = q.get("name", "")
                o = ops.OPS.get(name)
                if o and o.kind == "change":
                    return self._json({"status": "error", "code": "invalid_input",
                                       "message": f"{name} changes things: the page sends it with POST /api/call"}, 400)
                return self._json(self._op(name, json.loads(q.get("input") or "{}")))
            if u.path == "/api/status":
                return self._json(self._op("status", {}))
            if u.path == "/api/assets":
                return self._json(self._op("asset.list", {}))
            if u.path == "/api/asset":
                return self._json(self._op("asset.get", {"asset": q.get("id", "")}))
            if u.path == "/api/look":
                inp = {k: q[k] for k in ("asset", "view", "shading", "stage", "size", "bone", "pose") if q.get(k)}
                return self._json(self._op("look", inp))
            if u.path == "/api/runs":
                return self._json({"runs": _runs(int(q.get("n") or 80))})
            if u.path == "/api/run":
                return self._json(_run(q.get("id", "")))
            if u.path == "/api/jobs":                 # the tray asks every few seconds: read straight from the queue
                from .. import jobs                    # (as jobs.list does) without a run folder for each look
                return self._json({"counts": jobs.counts(), "jobs": jobs.recent(int(q.get("n") or 12))})
            if u.path == "/api/job":
                from .. import jobs
                return self._json(jobs.get(q.get("id", "")) or {"error": "no such job"})
            if u.path == "/api/doc":
                return self._json(_doc(q.get("name", "README.md")))
            if u.path == "/api/who":
                return self._json({"who": _who()})
            if u.path == "/file":
                p = _safe_file(q.get("path", ""))
                if not p:
                    return self._send(404, b"not found", "text/plain")
                return self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            return self._send(404, b"not found", "text/plain")
        except Exception as e:  # noqa: BLE001
            log.get("window").exception("GET %s failed", self.path)
            return self._json({"status": "error", "message": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if u.path == "/api/upload":
                if n <= 0 or n > UPLOAD_MAX:
                    return self._json({"status": "error", "message": "nothing sent, or over 2 GB"}, 400)
                raw = unquote(self.headers.get("X-Filename") or "upload.bin")
                name = re.sub(r"[^A-Za-z0-9._ -]+", "_", Path(raw).name).strip() or "upload.bin"
                d = paths.ensure(paths.local() / "uploads")
                to = d / f"{datetime.now():%Y%m%d-%H%M%S}_{name}"
                left = n
                with open(to, "wb") as f:
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 20, left))
                        if not chunk:
                            break
                        f.write(chunk)
                        left -= len(chunk)
                log.get("window").info("upload kept: %s (%d bytes)", to, n)
                return self._json({"status": "done", "result": {"path": str(to), "file": to.relative_to(paths.root())
                                                                .as_posix(), "bytes": n}})
            body = json.loads(self.rfile.read(n) or b"{}")
            if u.path == "/api/call":
                return self._json(self._op(str(body.get("op") or ""), body.get("input") or {}, _who(),
                                           bool(body.get("dry_run"))))
            return self._send(404, b"not found", "text/plain")
        except Exception as e:  # noqa: BLE001
            log.get("window").exception("POST %s failed", self.path)
            return self._json({"status": "error", "message": f"{type(e).__name__}: {e}"}, 500)


def _free_port(want: int | None) -> int:
    for p in ([want] if want else []) + list(range(FIRST_PORT, FIRST_PORT + 30)) + [0]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("no free port")


def _already() -> str | None:
    f = paths.local() / "run" / "window.json"
    try:
        w = json.loads(f.read_text(encoding="utf-8"))
        with socket.create_connection(("127.0.0.1", int(w["port"])), timeout=0.5):
            return w["url"]
    except Exception:  # noqa: BLE001
        return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    paths.apply_env()
    url = _already()
    if url and "--port" not in argv:
        print(f"The window is already running: {url}")
        if "--no-open" not in argv:
            webbrowser.open(url)
        return 0
    want = int(argv[argv.index("--port") + 1]) if "--port" in argv else (settings.load().get("window") or {}).get("port")
    port = _free_port(int(want) if want else None)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    (paths.ensure(paths.local() / "run") / "window.json").write_text(
        json.dumps({"url": url, "port": port, "pid": os.getpid()}, indent=1), encoding="utf-8")
    log.get("window").info("window serving at %s (pid %d)", url, os.getpid())
    print(f"Polysmith's window: {url}   (this window keeps it running; close it to stop)")
    _load_ops()
    if "--no-open" not in argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
