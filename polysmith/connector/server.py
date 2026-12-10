"""Polysmith as an MCP connector (section 8 of the plan): an assistant drives every operation from a chat.

    local\\venv_mcp\\Scripts\\python.exe -m polysmith.connector            the server (the assistant's app starts it; stdio)
    local\\venv_mcp\\Scripts\\python.exe -m polysmith.connector --check    the self-test: the tools, and Polysmith answering
    local\\venv_mcp\\Scripts\\python.exe -m polysmith.connector --config-block   the entry for the app's settings file

The pattern is RPG_Forge's connector: it runs in its own small environment (local\\venv_mcp: the MCP library and Pillow),
so Polysmith's own environment is never touched; it holds no Polysmith logic: every operation runs in Polysmith's own
environment (local\\venv), one process a call, so each call runs the newest code. Seven tools:

  polysmith_status    everything at a glance             polysmith_job       one job
  polysmith_search    find an operation and its input    polysmith_wait      wait (up to 50 s) for a job, then show it
  polysmith_call      run one operation                  polysmith_look      a picture of an asset (the important one)
  polysmith_pictures  any picture in the work folder, downsized

It listens on no network port and writes only inside Polysmith's folder: logs\\ and work\\.
"""
from __future__ import annotations

import io
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from .. import jobs, paths

ROOT = paths.ROOT
WIN = sys.platform == "win32"
log = logging.getLogger("polysmith.connector")
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".webp")
WAIT_MAX = 50
OP_TIMEOUT = 900

INSTRUCTIONS = """Polysmith makes game-ready 3D characters and objects. Everything is done by named operations; you look at
renders, you never move vertices.

How to use it:
- polysmith_status first. polysmith_search finds the operation for what you want with its exact input; polysmith_call runs it.
- Sign every change with who = your own name. Try dry_run first when unsure. Give an idempotency_key when you might retry.
- Long work (mesh.tidy, mark.views, gate.run) answers at once with a job id: polysmith_wait shows it when it is done.
- Sizes are in metres, Y is up, the model's front faces +Z. Every changing operation checkpoints first; asset.rollback puts
  any stage back. Nothing is deleted.
- Look often: polysmith_look (view, shading: textured, clay, wire, normals, weights, uv). Marks: mark.views, then mark.add
  in a view's pixels, then mark.lift; the lifted marks are drawn on every later look.
- The gate: gate.run, look at its stills, then gate.result with pass, or fail with named defects and where each is."""


def _venv_python() -> str:
    for p in (ROOT / "local" / "venv" / "Scripts" / "python.exe", ROOT / "local" / "venv" / "bin" / "python"):
        if p.exists():
            return str(p)
    return sys.executable


def run_op(req: dict, timeout: float = OP_TIMEOUT) -> dict:
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["POLYSMITH_ROOT"] = str(ROOT)
    kw = {"creationflags": 0x08000000} if WIN else {}            # CREATE_NO_WINDOW: no console flashes
    t0 = time.time()
    try:
        p = subprocess.run([_venv_python(), "-m", "polysmith.ops"], input=json.dumps(req, default=str),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ROOT), env=env,
                           timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        return {"status": "error", "code": "outcome_unknown",
                "message": f"Polysmith took longer than {int(timeout)} s on {req.get('op')}; it may still be working",
                "next": "polysmith_status in a minute; look before calling again"}
    lines = [ln for ln in (p.stdout or "").splitlines() if ln.strip()]
    try:
        ans = json.loads(lines[-1])
    except (IndexError, ValueError):
        return {"status": "error", "code": "internal",
                "message": f"Polysmith gave no answer (exit {p.returncode}): {(p.stderr or '')[-800:]}",
                "next": "logs\\polysmith_<date>.log"}
    log.info("connector: %s -> %s (%.1f s)", req.get("op"), ans.get("status"), time.time() - t0)
    return ans


def _text(ans) -> str:
    return json.dumps(ans, indent=1, ensure_ascii=False, default=str)


def picture_path(path: str) -> Path:
    p = Path(str(path))
    p = (p if p.is_absolute() else ROOT / p).resolve()
    work = (ROOT / "work").resolve()
    if work not in p.parents:
        raise ValueError("only pictures inside the work folder can be shown")
    if p.suffix.lower() not in PICTURE_TYPES:
        raise ValueError(f"not a picture ({', '.join(PICTURE_TYPES)})")
    if not p.is_file():
        raise FileNotFoundError(f"no picture at {path}")
    return p


def picture_bytes(path: str, max_side: int = 1024) -> tuple[bytes, str]:
    """(JPEG bytes, a line about it): downsized, transparency laid on grey."""
    from PIL import Image as PILImage
    p = picture_path(path)
    max_side = max(64, min(int(max_side or 1024), 2048))
    with PILImage.open(p) as im:
        size = im.size
        im.thumbnail((max_side, max_side))
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = PILImage.new("RGB", im.size, (96, 98, 104))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
    rel = p.relative_to(ROOT.resolve()).as_posix()
    return buf.getvalue(), f"{rel}: {size[0]}x{size[1]}, shown at {im.size[0]}x{im.size[1]}"


def _search_local(query: str) -> dict:
    """The operations' descriptions, read from Polysmith's own environment (one quick call)."""
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(ROOT)
    kw = {"creationflags": 0x08000000} if WIN else {}
    p = subprocess.run([_venv_python(), "-c", "import json,sys; from polysmith import ops; "
                        "print(json.dumps(ops.search(sys.argv[1])))", query], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(ROOT), env=env, timeout=120, **kw)
    try:
        return json.loads([ln for ln in p.stdout.splitlines() if ln.strip()][-1])
    except (IndexError, ValueError):
        return {"status": "error", "message": (p.stderr or "")[-800:]}


def build_server():
    try:
        from mcp.server.mcpserver import MCPServer as Server, Image
    except ImportError:                                           # the 1.x library
        from mcp.server.fastmcp import FastMCP as Server, Image

    server = Server("polysmith", instructions=INSTRUCTIONS)

    def tool(description: str):
        def deco(fn):
            try:
                return server.tool(description=description, structured_output=False)(fn)
            except TypeError:
                return server.tool(description=description)(fn)
        return deco

    def with_pictures(ans: dict, pics: list[str], max_side: int = 1024):
        out = [_text(ans)]
        for pth in pics:
            try:
                data, line = picture_bytes(pth, max_side)
                out += [line, Image(data=data, format="jpeg")]
            except Exception as ex:  # noqa: BLE001 - the words still go back
                out.append(f"(the picture {pth} could not be shown: {ex})")
        return out

    def job_answer(job_id: str):
        j = jobs.get(job_id)
        if not j:
            return _text({"status": "error", "code": "not_found", "message": f"no job {job_id!r}",
                          "next": "polysmith_call jobs.list"})
        ans = j.get("answer") or {}
        res = ans.get("result") or {}
        pics = []
        if j["state"] == "done":
            pics = (res.get("stills") or [])[:4] or [v["picture"] for v in (res.get("views") or [])[:3]]
        return with_pictures(j, pics, 768)

    @tool("Everything at a glance: the job queue, the card, ComfyUI, Blender, the gate, the disk, the newest assets and "
          "what waits for a look. Start here.")
    def polysmith_status():
        return _text(run_op({"op": "status"}, timeout=120))

    @tool("Find the operation for what you want, with its exact input. Words like 'take in a model', 'tidy', 'measure', "
          "'mark', 'gate', 'roll back'. Empty: every operation.")
    def polysmith_search(query: str = ""):
        return _text(_search_local(query))

    @tool("Run one operation (polysmith_search shows them). input: its fields. who: your own name as you sign (needed for "
          "every change). dry_run: true says what would happen and changes nothing. idempotency_key: any unique words; a "
          "retried call with the same key is never done twice. Long work answers with a job id at once.")
    def polysmith_call(op: str, input: dict | None = None, who: str = "", dry_run: bool = False, idempotency_key: str = ""):
        return _text(run_op({"op": op, "input": input or {}, "who": who, "dry_run": bool(dry_run), "key": idempotency_key}))

    @tool("One job: its state and, when done, its answer, with its first pictures.")
    def polysmith_job(job_id: str):
        return job_answer(job_id)

    @tool(f"Wait for a job to finish (at most {WAIT_MAX} s a call), then show it as polysmith_job does. Call again if it "
          "is still going.")
    def polysmith_wait(job_id: str, seconds: int = WAIT_MAX):
        end = time.time() + max(1, min(int(seconds or WAIT_MAX), WAIT_MAX))
        while time.time() < end:
            st, _p = jobs.find(job_id)
            if st in ("done", "failed") or st is None:
                break
            time.sleep(1.5)
        return job_answer(job_id)

    @tool("A picture of an asset. view: front, back, left, right, top, bottom, three_quarter (side = left), or a camera. "
          "shading: textured, clay, wire (wire over clay), normals, weights (with bone), uv, flow. pose: rest. stage: any "
          "stage (default the current one). Marks lifted onto the model are drawn over it. Sizes in metres, Y up, front +Z.")
    def polysmith_look(asset: str, view: str = "front", shading: str = "clay", pose: str = "rest", stage: str = "",
                       size: int = 768, bone: str = "", marks: bool = True):
        ans = run_op({"op": "look", "who": "look", "input": {"asset": asset, "view": view, "shading": shading, "pose": pose,
                                                             "stage": stage or None, "size": size, "bone": bone,
                                                             "marks": marks}})
        pic = (ans.get("result") or {}).get("picture") if ans.get("status") == "done" else None
        return with_pictures(ans, [pic] if pic else [], max(256, min(int(size or 768), 1536)))

    @tool("Look at any picture in the work folder by its path (as other tools give it, e.g. "
          "'work/<asset>/gate/<run>/turn_045.png'), downsized to max_side pixels (default 1024, at most 2048).")
    def polysmith_pictures(path: str, max_side: int = 1024):
        try:
            data, line = picture_bytes(path, max_side)
        except Exception as ex:  # noqa: BLE001
            return _text({"status": "error", "code": "not_found" if isinstance(ex, FileNotFoundError) else "invalid_input",
                          "message": str(ex), "next": "use a path another tool gave"})
        return [line, Image(data=data, format="jpeg")]

    server._polysmith_tools = ["polysmith_status", "polysmith_search", "polysmith_call", "polysmith_job",
                               "polysmith_wait", "polysmith_look", "polysmith_pictures"]
    return server


def config_block() -> dict:
    py = ROOT / "local" / "venv_mcp" / ("Scripts/python.exe" if WIN else "bin/python")
    return {"polysmith": {"command": str(py), "args": ["-m", "polysmith.connector"], "env": {"PYTHONPATH": str(ROOT)}}}


def _log_to_file() -> None:
    from .. import log as plog
    try:
        plog.setup()                                       # the day's log; never stdout (stdout is the line to the app)
    except Exception:  # noqa: BLE001
        pass


def check() -> int:
    ok = True
    try:
        import importlib.metadata as md
        print(f"The MCP library: {md.version('mcp')}")
    except Exception as ex:  # noqa: BLE001
        print(f"The MCP library is NOT installed ({ex}): run mcp_setup.bat")
        return 1
    try:
        s = build_server()
        print(f"The connector's tools: {', '.join(s._polysmith_tools)}")
    except Exception as ex:  # noqa: BLE001
        print(f"The connector did not build: {type(ex).__name__}: {ex}")
        return 1
    print(f"Polysmith's own Python: {_venv_python()}")
    ans = run_op({"op": "status"}, timeout=120)
    if ans.get("status") != "done":
        ok = False
        print(f"Polysmith did NOT answer: {ans.get('message')}")
    else:
        r = ans["result"]
        print(f"Polysmith answers. Jobs: {r.get('jobs')}. Assets: {len(r.get('assets') or [])}. "
              f"Blender set: {r['blender']['path_exists']}. Engine set: {r['gate_engine']['path_exists']}.")
    found = _search_local("")
    print(f"Operations: {len(found.get('operations') or [])}.")
    try:
        from PIL import Image as _I  # noqa: F401
        print("Pictures: Pillow is there.")
    except Exception as ex:  # noqa: BLE001
        ok = False
        print(f"Pictures: NOT OK ({ex}): is Pillow installed in local\\venv_mcp?")
    print("OK: the connector is ready." if ok else "Something above is not right.")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    paths.apply_env()
    if "--check" in argv:
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(errors="replace")
            except Exception:  # noqa: BLE001
                pass
        return check()
    if "--config-block" in argv:
        print(json.dumps(config_block(), indent=2))
        return 0
    _log_to_file()
    log.info("connector: started (pid %d)", os.getpid())
    build_server().run("stdio")
    return 0
