"""The window (section 10 of the plan): a local web page served by the service, opened by polysmith.bat.

    python -m polysmith window [--no-open] [--port N]

It listens on this computer only (127.0.0.1), on the first free port from 8770 (or the one the settings name, "window":
{"port": N}), and writes where it is to local\\run\\window.json. Every button calls the same operations the connector
calls (ops.handle), so a person and an assistant see the same state. Standard library only: no web framework.

    GET  /                      the page (static/index.html)
    GET  /static/...            the page's files (three.js is vendored under static/vendor/three, MIT)
    GET  /api/status            ops "status"
    GET  /api/assets            ops "asset.list"
    GET  /api/asset?id=...      ops "asset.get"
    GET  /api/look?asset=&view=&shading=&stage=   ops "look" (a picture; Blender makes it if missing)
    GET  /api/runs              the newest run folders under logs\\runs
    GET  /api/run?id=...        one run: command.json, result.json, the end of output.log
    GET  /file?path=work/...    a file under work\\ (models, pictures) or logs\\runs\\
    POST /api/call              {"op", "input", "dry_run"}: any operation, signed as the window's person
"""
from __future__ import annotations

import json
import mimetypes
import os
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import log, paths, settings

STATIC = Path(__file__).with_name("static")
FIRST_PORT = 8770
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("model/gltf-binary", ".glb")


def _who() -> str:
    return str((settings.load().get("window") or {}).get("who") or "a person, in the window")


def _runs(n: int = 60) -> list[dict]:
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
        out["output_tail"] = text[-12000:]
    except OSError:
        out["output_tail"] = ""
    return out


def _safe_file(rel: str) -> Path | None:
    p = (paths.root() / rel).resolve()
    for allowed in (paths.work().resolve(), (paths.logs() / "runs").resolve()):
        if allowed == p or allowed in p.parents:
            return p if p.is_file() else None
    return None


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
        from .. import ops
        return ops.handle({"op": op, "input": inp, "who": who, "dry_run": dry})

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path.startswith("/static/"):
                p = (STATIC / u.path[len("/static/"):]).resolve()
                if STATIC.resolve() not in p.parents or not p.is_file():
                    return self._send(404, b"not found", "text/plain")
                return self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            if u.path == "/api/status":
                return self._json(self._op("status", {}))
            if u.path == "/api/assets":
                return self._json(self._op("asset.list", {}))
            if u.path == "/api/asset":
                return self._json(self._op("asset.get", {"asset": q.get("id", "")}))
            if u.path == "/api/look":
                inp = {k: q[k] for k in ("asset", "view", "shading", "stage", "size", "bone") if q.get(k)}
                return self._json(self._op("look", inp))
            if u.path == "/api/runs":
                return self._json({"runs": _runs()})
            if u.path == "/api/run":
                return self._json(_run(q.get("id", "")))
            if u.path == "/api/job":
                return self._json(self._op("jobs.get", {"id": q.get("id", "")}))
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
    if "--no-open" not in argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
