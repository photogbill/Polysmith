"""Phase 1's "Done when", run from the connector alone (phase1_test.bat). It starts the connector exactly as the
assistant's app does (stdio) and talks to it with the MCP library's own client, so nothing here reaches past the seven
tools:

  1. polysmith_status
  2. a model already on this computer is taken in (asset.new)             - local\\test_model.json names it
  3. tidied (mesh.tidy, a job; polysmith_wait)
  4. measured (mesh.measure)
  5. looked at in clay and in wire (polysmith_look)
  6. sent through the gate (gate.run, a job), and one of its stills looked at (polysmith_pictures)
  7. marks: mark.views; a line along one leg on the front view, picked from the front picture's own outline; mark.add;
     mark.lift; looked at from the left (polysmith_look) with the lifted mark drawn on it
  8. rolled back a stage (asset.rollback), and the record checked

local\\test_model.json (never pushed): {"file": "<a .glb>", "name": "...", "kind": "prop", "tier": "named",
                                       "height_m": 0.65}

Everything the connector answered, and every picture it returned, is kept in logs\\runs\\<stamp>_phase1_test\\.
The checks at the end say plainly what passed and what did not.
"""
from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

from .. import log, paths

WHO = "phase 1 test"


def _content(res) -> tuple[str, list[bytes]]:
    text, images = [], []
    for c in getattr(res, "content", None) or []:
        t = getattr(c, "type", "")
        if t == "text":
            text.append(c.text)
        elif t == "image":
            images.append(base64.b64decode(c.data))
    return "\n".join(text), images


def _json_first(text: str) -> dict:
    try:
        return json.loads(text.split("\n")[0] if not text.lstrip().startswith("{") else text[: text.rfind("}") + 1])
    except ValueError:
        pass
    i, depth = text.find("{"), 0
    for k in range(i, len(text)):
        depth += {"{": 1, "}": -1}.get(text[k], 0)
        if depth == 0 and k > i:
            try:
                return json.loads(text[i: k + 1])
            except ValueError:
                break
    return {}


def _line_on_leg(png: bytes) -> list[list[int]]:
    """A vertical line along the longest solid run of the front picture's outline in its lower half: one leg."""
    import io

    from PIL import Image
    im = Image.open(io.BytesIO(png))
    if "A" not in im.getbands():
        raise RuntimeError("the front picture has no outline (no transparency)")
    a = im.getchannel("A")
    w, h = a.size
    px = a.load()
    best = (0, 0, 0, 0)
    for x in range(int(w * 0.05), int(w * 0.95), 2):
        run_start, run = None, 0
        for y in range(int(h * 0.45), h):
            if px[x, y] > 200:
                if run_start is None:
                    run_start = y
                run = y - run_start + 1
                if run > best[0]:
                    best = (run, x, run_start, y)
            else:
                run_start, run = None, 0
    run, x, y0, y1 = best
    if run < 20:
        raise RuntimeError("no solid run long enough to mark in the front picture")
    inset = int(run * 0.12)
    return [[x, y0 + inset], [x, y1 - inset]]


async def _go(r, cfg: dict) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(paths.ROOT)
    params = StdioServerParameters(command=sys.executable, args=["-m", "polysmith.connector"], env=env,
                                   cwd=str(paths.ROOT))
    checks: dict = {}
    shown = r.folder / "pictures"
    shown.mkdir(exist_ok=True)

    async with stdio_client(params) as (rd, wr):
        async with ClientSession(rd, wr) as s:
            await s.initialize()
            tools = [t.name for t in (await s.list_tools()).tools]
            r.say(f"connector tools: {', '.join(tools)}")
            checks["seven tools"] = len(tools) == 7

            async def tool(name, args, tag=""):
                t0 = time.time()
                res = await s.call_tool(name, args)
                text, imgs = _content(res)
                (r.folder / f"{len(list(r.folder.glob('*.txt'))):02d}_{name}_{tag}.txt").write_text(text, encoding="utf-8")
                for i, b in enumerate(imgs):
                    (shown / f"{name}_{tag}_{i}.jpg").write_bytes(b)
                r.say(f"{name} {tag}: {len(text)} characters, {len(imgs)} picture(s), {time.time() - t0:.1f} s")
                return _json_first(text), imgs

            async def call(op, inp, tag=""):
                ans, imgs = await tool("polysmith_call", {"op": op, "input": inp, "who": WHO}, tag or op)
                if ans.get("status") == "running":
                    jid = ans["job"]
                    for _ in range(60):
                        ans, imgs = await tool("polysmith_wait", {"job_id": jid}, f"{op}_wait")
                        if ans.get("state") in ("done", "failed"):
                            break
                    ans = ans.get("answer") or ans
                r.detail(f"{op}: {json.dumps(ans)[:3000]}")
                if ans.get("status") != "done":
                    r.say(f"  {op}: {ans.get('status')} - {ans.get('message', '')[:600]}")
                return ans, imgs

            st, _ = await tool("polysmith_status", {}, "first")
            checks["status answers"] = st.get("status") == "done"

            inp = {"file": cfg["file"], "name": cfg.get("name") or "phase 1 test", "kind": cfg.get("kind", "prop"),
                   "tier": cfg.get("tier", "named"), "test_only": True}
            if cfg.get("height_m"):
                inp["size"] = {"height": float(cfg["height_m"])}
            a, _ = await call("asset.new", inp)
            checks["taken in"] = a.get("status") == "done"
            if not checks["taken in"]:
                return checks
            aid = a["result"]["asset"]
            r.say(f"asset {aid}: as given {a['result']['size_m_as_given']}")

            t, _ = await call("mesh.tidy", {"asset": aid})
            checks["tidied"] = t.get("status") == "done"
            if checks["tidied"]:
                r.say(f"  tidy: {json.dumps(t['result']['tidy'].get('size_after_m'))}, "
                      f"removed {t['result']['tidy'].get('removed_vertices')} vertices in scraps")

            m, _ = await call("mesh.measure", {"asset": aid})
            checks["measured"] = m.get("status") == "done"
            for line in (m.get("result") or {}).get("lines") or []:
                r.say("  " + line)
            if cfg.get("height_m") and checks["measured"]:
                h = m["result"]["numbers"]["size_m"]["height"]
                checks["real size after tidy"] = abs(h / float(cfg["height_m"]) - 1) < 0.02

            for view, shading in (("front", "clay"), ("three_quarter", "wire")):
                lk, imgs = await tool("polysmith_look", {"asset": aid, "view": view, "shading": shading}, f"{view}_{shading}")
                checks[f"look {shading}"] = lk.get("status") == "done" and len(imgs) == 1

            g, gimgs = await call("gate.run", {"asset": aid})
            checks["gate ran"] = g.get("status") == "done"
            if checks["gate ran"]:
                gr = g["result"]
                r.say(f"  gate: {gr['state']}; {len(gr['stills'])} stills; engine {gr.get('engine')} on {gr.get('adapter')}")
                for line in gr.get("lines") or []:
                    r.say("  " + line)
                if gr["stills"]:
                    pic, imgs = await tool("polysmith_pictures", {"path": gr["stills"][0]}, "gate_still")
                    checks["gate still seen"] = len(imgs) == 1
                checks["gate stills"] = len(gr["stills"]) >= 9

            mv, _ = await call("mark.views", {"asset": aid})
            checks["mark views"] = mv.get("status") == "done"
            if checks["mark views"]:
                for v in mv["result"]["views"]:
                    r.say(f"  view {v['view']}: Blender's outline and Polysmith's own agree {v['outline_agreement']}")
                worst = mv["result"].get("outline_agreement_worst")
                checks["Blender and Polysmith agree on the outline (>= 0.97)"] = worst is not None and worst >= 0.97
                front = next(v for v in mv["result"]["views"] if v["view"] == "front")
                pic, imgs = await tool("polysmith_pictures", {"path": front["picture"], "max_side": 2048}, "front_full")
                full = (paths.ROOT / front["picture"]).read_bytes()
                line = _line_on_leg(full)
                r.say(f"  the line: {line} on the front view")
                ad, _ = await call("mark.add", {"asset": aid, "name": "leg_line", "view": "front", "kind": "line",
                                                "points": line, "purpose": "test", "width": 6})
                checks["mark added"] = ad.get("status") == "done"
                lf, _ = await call("mark.lift", {"asset": aid, "names": ["leg_line"]})
                checks["mark lifted"] = lf.get("status") == "done"
                if checks["mark lifted"]:
                    mk = lf["result"]["marks"][0]
                    r.say("  " + mk["line"])
                    pv = mk["views"][0]
                    back = pv.get("centres_back_on_mark") or {}
                    r.say(f"  each lifted triangle's centre against the line: {back}")
                    checks["lifted triangles lie on the line (>= 0.95 within their own size)"] = (back.get("share") or 0) >= 0.95
                    checks["it landed on the front of the model (z > 0)"] = mk.get("triangles", 0) > 0 and mk["centre_m"][2] > 0
                    # the leg the line is on is seen best from its own side: left of the front picture is the model's right
                    side = "right" if line[0][0] < 384 else "left"
                    lk, imgs = await tool("polysmith_look", {"asset": aid, "view": side, "shading": "clay"}, f"{side}_with_mark")
                    drawn = (lk.get("result") or {}).get("marks_drawn") or []
                    px = sum(d.get("pixels", 0) for d in drawn)
                    r.say(f"  seen from the {side}: the lifted mark covers {px} pixels")
                    checks["seen from the side, the mark is drawn on the model"] = px > 0
                    lk2, _ = await tool("polysmith_look", {"asset": aid, "view": "three_quarter", "shading": "textured"},
                                        "three_quarter_with_mark")

            rb, _ = await call("asset.rollback", {"asset": aid, "steps": 1})
            checks["rolled back a stage"] = rb.get("status") == "done"
            got, _ = await call("asset.get", {"asset": aid})
            if got.get("status") == "done":
                r.say(f"  now current: {got['result']['current']}; stages: "
                      + ", ".join(x["stage"] + (" (rolled back)" if x["rolled_back"] else "") for x in got["result"]["stages"]))
                checks["current is the stage before"] = got["result"]["current"].startswith("00_")
            checks["asset"] = aid
    return checks


def main() -> int:
    paths.apply_env()
    cfg_p = paths.local() / "test_model.json"
    with log.run("phase1_test", sys.argv, who=WHO) as r:
        if not cfg_p.is_file():
            r.say(f"No test model named: write {cfg_p} as {{\"file\": \"<a .glb on this computer>\", \"height_m\": 0.65}}")
            r.result({"ok": False})
            return 1
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        try:
            checks = asyncio.run(_go(r, cfg))
        except Exception as e:  # noqa: BLE001
            import traceback
            r.detail(traceback.format_exc())
            r.say(f"The test stopped: {type(e).__name__}: {e}")
            checks = {"finished": False}
        r.say("")
        r.say("== Phase 1, from the connector alone ==")
        bad = 0
        for k, v in checks.items():
            if k == "asset":
                continue
            r.say(f"  {'PASS' if v else 'FAIL'}  {k}")
            bad += 0 if v else 1
        r.say(f"Pictures the connector returned: {r.folder / 'pictures'}")
        r.say(f"The asset: work\\{checks.get('asset', '?')}   This run: {r.folder}")
        r.say("All passed." if not bad else f"{bad} check(s) did not pass.")
        r.result({"checks": checks, "ok": not bad})
        return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
