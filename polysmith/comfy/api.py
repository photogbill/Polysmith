"""Talking to one ComfyUI through its own published interface: /system_stats, /object_info, /models/<folder>,
/upload/image, /prompt, /queue, /history/<id>, /view, /free, /interrupt.

Copied from RPG_Forge's forge/threed/comfyapi.py (proven on hundreds of models) and widened for any ComfyUI: an
address of any kind, an optional key sent as the X-API-Key header, and an optional route prefix (Comfy Cloud serves the
same routes under /api). Nothing here assumes where a ComfyUI lives, which port it uses, or that it shares a disk.
"""
from __future__ import annotations

import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

MEMORY_WORDS = ("out of memory", "outofmemory", "oom", "allocat", "cuda error", "not enough memory", "paging file")


class OutOfMemory(RuntimeError):
    """ComfyUI said, in its own words, that the card or the computer ran out of memory. Never simply retried."""


class Comfy:
    """One ComfyUI. `conn` is a connection from the settings (url, key, api_prefix) or a bare address."""

    def __init__(self, conn: dict | str):
        c = {"url": conn} if isinstance(conn, str) else dict(conn)
        self.name = c.get("name") or c["url"]
        self.url = str(c["url"]).rstrip("/")
        self.prefix = "/" + str(c.get("api_prefix") or "").strip("/") if c.get("api_prefix") else ""
        self.key = c.get("key") or ""
        self.conn = c

    # ------------------------------------------------------------------ plumbing
    def _req(self, path: str, data: bytes | None = None, headers: dict | None = None) -> urllib.request.Request:
        h = {"User-Agent": "Polysmith"}
        if self.key:
            h["X-API-Key"] = self.key
        h.update(headers or {})
        return urllib.request.Request(self.url + self.prefix + path, data=data, headers=h)

    def get(self, path: str = "", timeout: float = 30.0):
        with urllib.request.urlopen(self._req(path), timeout=timeout) as r:
            raw = r.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}

    def post(self, path: str, body: dict, timeout: float = 60.0) -> dict:
        """POST, and when ComfyUI says no, keep what it said (it answers 400 with the reasons in the body)."""
        req = self._req(path, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                return {"http_error": e.code, **json.loads(raw)}
            except Exception:
                return {"http_error": e.code, "error": raw[:4000]}

    # ------------------------------------------------------------------ reading
    def system_stats(self, timeout: float = 10.0) -> dict:
        return self.get("/system_stats", timeout=timeout)

    def is_up(self, timeout: float = 4.0) -> bool:
        try:
            self.system_stats(timeout=timeout)
            return True
        except Exception:
            return False

    def object_info(self, timeout: float = 300) -> dict:
        return self.get("/object_info", timeout=timeout)

    def model_folders(self, timeout: float = 30) -> list[str]:
        """The model folders this ComfyUI knows (GET /models)."""
        r = self.get("/models", timeout=timeout)
        return list(r) if isinstance(r, list) else []

    def models(self, folder: str, timeout: float = 60) -> list[str]:
        """The files ComfyUI sees in one model folder (GET /models/<folder>). [] for a folder it does not know."""
        try:
            r = self.get("/models/" + urllib.parse.quote(folder), timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
            raise
        return [str(x) for x in r] if isinstance(r, list) else []

    def queue(self, timeout: float = 8.0) -> dict:
        """{'running': [...], 'pending': [...]} with each entry's prompt id and client id."""
        q = self.get("/queue", timeout=timeout)

        def items(xs):
            out = []
            for x in xs or []:
                # [number, prompt_id, prompt, extra_data, outputs_to_execute]
                pid = x[1] if isinstance(x, list) and len(x) > 1 else None
                extra = x[3] if isinstance(x, list) and len(x) > 3 and isinstance(x[3], dict) else {}
                out.append({"prompt_id": pid, "client_id": extra.get("client_id")})
            return out
        return {"running": items(q.get("queue_running")), "pending": items(q.get("queue_pending"))}

    def queue_count(self, timeout: float = 8.0) -> int | None:
        """How many requests it has running or waiting; None when it is not answering at all."""
        try:
            q = self.queue(timeout=timeout)
            return len(q["running"]) + len(q["pending"])
        except Exception:
            return None

    def memory_line(self) -> str:
        try:
            s = self.system_stats()
            d = (s.get("devices") or [{}])[0]
            return "graphics memory free %.1f of %.1f GB, memory free %.1f GB" % (
                d.get("vram_free", 0) / 2**30, d.get("vram_total", 0) / 2**30, s.get("system", {}).get("ram_free", 0) / 2**30)
        except Exception as e:  # noqa: BLE001 — the figures are only for the log
            return f"(no memory figures: {e})"

    # ------------------------------------------------------------------ changing
    def free(self) -> None:
        """Ask it to put its models away (frees the card for whoever is next)."""
        self.post("/free", {"unload_models": True, "free_memory": True})
        time.sleep(1)

    def upload_image(self, path: Path, subfolder: str = "polysmith", timeout: float = 120) -> str:
        """Send a picture to its input folder; returns the name a LoadImage node takes."""
        path = Path(path)
        boundary = uuid.uuid4().hex
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n".encode() + path.read_bytes() + b"\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\n{subfolder}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
            f"--{boundary}--\r\n".encode(),
        ]
        req = self._req("/upload/image", b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
        return f"{d['subfolder']}/{d['name']}" if d.get("subfolder") else d["name"]

    def run(self, prompt: dict, timeout_sec: int, poll: float = 2.0, on_wait=None, client_id: str | None = None) -> dict:
        """Send one request and wait for it. Returns the history entry; raises OutOfMemory or RuntimeError with
        ComfyUI's own words on failure, TimeoutError (after interrupting it and clearing its queue) when it takes
        longer than timeout_sec. `on_wait()` is called while waiting (the card lock's heartbeat)."""
        # The forge's BUILD 105: ComfyUI answers /prompt only after checking the whole request; just after it starts
        # that took over 60 s, so the post waits up to 10 minutes.
        res = self.post("/prompt", {"prompt": prompt, "client_id": client_id or uuid.uuid4().hex}, timeout=600.0)
        if "prompt_id" not in res:
            raise RuntimeError("ComfyUI would not take the request: " + json.dumps(res, ensure_ascii=False)[:6000])
        pid = res["prompt_id"]
        t0 = time.time()
        while time.time() - t0 < timeout_sec:
            time.sleep(poll)
            if on_wait:
                on_wait()
            try:
                hist = self.get(f"/history/{pid}", timeout=60)
            except Exception:  # noqa: BLE001 — a busy ComfyUI may not answer one poll
                continue
            entry = hist.get(pid)
            if not entry:
                continue
            status = entry.get("status") or {}
            if status.get("status_str") == "error":
                words = error_words(status)
                if any(w in words.lower() for w in MEMORY_WORDS):
                    raise OutOfMemory("ComfyUI ran out of memory:\n" + words)
                raise RuntimeError("ComfyUI reported an error:\n" + words)
            if status.get("completed") or status.get("status_str") == "success":
                return entry
        try:                                             # only our own request is stopped; never anyone else's
            running = [x["prompt_id"] for x in self.queue()["running"]]
        except Exception:  # noqa: BLE001
            running = []
        if pid in running:
            self.post("/interrupt", {})
        self.post("/queue", {"delete": [pid]})
        raise TimeoutError(f"no answer after {timeout_sec // 60} minutes; the request was stopped")

    def fetch(self, f: dict, timeout: float = 300) -> bytes:
        q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
        with urllib.request.urlopen(self._req(f"/view?{q}"), timeout=timeout) as r:
            return r.read()

    def collect(self, entry: dict, prefix: str, exts: tuple[str, ...], local_out: Path | None, since: float,
                target: Path) -> Path:
        """Put the file a finished request made at `target`: from ComfyUI's own output folder when it is on this
        computer (no copy over the network), else downloaded through /view. Raises when there is none."""
        import shutil
        if local_out is not None:
            made = newest_under(local_out, prefix, exts, since)
            if made is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(made, target)
                return target
        named = [f for f in output_files(entry, exts) if Path(f["filename"]).name.startswith(Path(prefix).name)]
        for f in named or output_files(entry, exts):
            data = self.fetch(f)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            return target
        raise RuntimeError(f"ComfyUI finished but no {'/'.join(exts)} file was found for {prefix} - its answer: "
                           + json.dumps(entry.get("outputs", {}))[:1500])


# ---------------------------------------------------------------------- helpers that need no connection

def error_words(status: dict) -> str:
    """ComfyUI's own account of a failed request: the node, the exception and the last lines of its traceback."""
    lines = []
    for kind, data in status.get("messages") or []:
        if kind == "execution_error" and isinstance(data, dict):
            lines.append(f"{data.get('node_type')} (node {data.get('node_id')}): {data.get('exception_type')}: "
                         f"{data.get('exception_message')}")
            lines.extend(str(x).rstrip() for x in (data.get("traceback") or [])[-25:])
    return "\n".join(lines) or json.dumps(status)[:4000]


def is_memory_or_time(e: Exception) -> bool:
    """A failure a smaller setting might get past (out of memory, too slow); anything else would fail the same way."""
    return isinstance(e, (OutOfMemory, TimeoutError)) or any(w in str(e).lower() for w in MEMORY_WORDS)


def output_files(entry: dict, exts: tuple[str, ...]) -> list[dict]:
    """Every file a finished request reports, of the given kinds: [{filename, subfolder, type}]."""
    found = []

    def walk(v):
        if isinstance(v, dict):
            name = v.get("filename") or v.get("file") or v.get("name")
            if isinstance(name, str) and name.lower().endswith(exts):
                found.append({"filename": name, "subfolder": v.get("subfolder", ""), "type": v.get("type", "output")})
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and v.lower().endswith(exts):
            p = Path(v.replace("\\", "/"))
            found.append({"filename": p.name, "subfolder": str(p.parent).replace("\\", "/").strip("."), "type": "output"})

    walk(entry.get("outputs") or {})
    return found


def newest_under(folder: Path, prefix: str, exts: tuple[str, ...], since: float) -> Path | None:
    """The newest file of the given kinds a ComfyUI wrote under <its output folder>/<prefix>* since a time."""
    base = (Path(folder) / prefix).parent
    stem = Path(prefix).name
    if not base.is_dir():
        return None
    found = [p for p in base.glob(stem + "*") if p.suffix.lower() in exts and p.stat().st_mtime >= since - 5]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def check_against(prompt: dict, info: dict) -> list[str]:
    """Compare a request with what the running ComfyUI says its nodes take; return what does not fit."""
    bad = []
    for nid, node in prompt.items():
        spec = info.get(node["class_type"])
        if spec is None:
            bad.append(f"node {nid}: ComfyUI has no node called {node['class_type']}")
            continue
        known = {**(spec.get("input", {}).get("required") or {}), **(spec.get("input", {}).get("optional") or {})}
        for key, val in node["inputs"].items():
            if key not in known:
                if "." in key and key.split(".")[0] in known:          # a dynamic choice's own setting
                    continue
                bad.append(f"node {nid} ({node['class_type']}): no input called {key}")
                continue
            kind = known[key][0]
            extra = known[key][1] if len(known[key]) > 1 and isinstance(known[key][1], dict) else {}
            options = kind if isinstance(kind, list) else extra.get("options")
            if options and isinstance(options[0], str) and not isinstance(val, list) and val not in options:
                bad.append(f"node {nid} ({node['class_type']}): {key} = {val!r} is not one of {options[:12]}")
    return bad
