"""Phase 2's "Done when", run from the connector alone (phase2_test.bat). It starts the connector exactly as the
assistant's app does (stdio) and talks to it with the MCP library's own client, so nothing here reaches past the tools:

  1. polysmith_status
  2. a fresh head asset from the picked subject (head.new): its likeness target, its portrait, its rigged body
     - local\\head_subject.json names them (never pushed)
  3. the whole chain in one call (recipe.head_only, a job; polysmith_wait until it ends): landmarks, fit, delight, bake,
     skin detail, eyes, mouth, shapes, levels, the join onto the body, the gate's head set
  4. the gate's stills that the look is judged on, looked at through polysmith_pictures (eyes close, mouth close, blink,
     jaw open, smile, one viseme, the head on its body under the game's light)

The checks at the end say what the numbers say: every step finished, the shapes are all there and checked clean, the
landmark error is under the mark, the gameplay head was made, the gate measured and waits for a look. The look itself
(gate.result: pass, or fail with named defects and where) is given by whoever looks at the stills.

Everything the connector answered, and every picture it returned, is kept in logs\\runs\\<stamp>_phase2_test\\.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time

from .. import log, paths
from .phase1_test import _content, _json_first

WHO = "phase 2 test"
LOOK_AT = ["eyes_close", "mouth_close", "blink", "jaw_open", "smile", "viseme_oh", "on_body_close", "on_body_shoulders"]


async def _go(r, s: dict) -> dict:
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
        async with ClientSession(rd, wr) as ses:
            await ses.initialize()
            tools = [t.name for t in (await ses.list_tools()).tools]
            r.say(f"connector tools: {', '.join(tools)}")

            async def tool(name, args, tag=""):
                t0 = time.time()
                res = await ses.call_tool(name, args)
                text, imgs = _content(res)
                (r.folder / f"{len(list(r.folder.glob('*.txt'))):02d}_{name}_{tag}.txt").write_text(text, encoding="utf-8")
                for i, b in enumerate(imgs):
                    (shown / f"{name}_{tag}_{i}.jpg").write_bytes(b)
                r.say(f"{name} {tag}: {len(text)} characters, {len(imgs)} picture(s), {time.time() - t0:.1f} s")
                return _json_first(text), imgs

            async def call(op, inp, tag="", waits=90):
                ans, imgs = await tool("polysmith_call", {"op": op, "input": inp, "who": WHO}, tag or op)
                if ans.get("status") == "running":
                    jid = ans["job"]
                    for _ in range(waits):                       # polysmith_wait holds up to 50 s each time
                        ans, imgs = await tool("polysmith_wait", {"job_id": jid}, f"{op}_wait")
                        if ans.get("state") in ("done", "failed"):
                            break
                    ans = ans.get("answer") or ans
                r.detail(f"{op}: {json.dumps(ans)[:6000]}")
                if ans.get("status") != "done":
                    r.say(f"  {op}: {ans.get('status')} - {str(ans.get('message', ''))[:800]}")
                return ans, imgs

            st, _ = await tool("polysmith_status", {}, "first")
            checks["status answers"] = st.get("status") == "done"

            a, _ = await call("head.new", {"name": "head_p2test", "target": s["target"], "portrait": s["portrait"],
                                           "body": s.get("body") or "", "tier": s.get("tier") or "principal",
                                           "test_only": True})
            checks["head asset made"] = a.get("status") == "done"
            if not checks["head asset made"]:
                return checks
            aid = a["result"]["asset"]
            checks["asset"] = aid
            r.say(f"asset {aid}")

            rc, _ = await call("recipe.head_only", {"asset": aid}, waits=72)
            res = rc.get("result") or {}
            ran = res.get("ran") or []
            for step in ran:
                r.say(f"  {step['op']}: {step.get('status')} ({step.get('stage')})")
            if res.get("stopped_at"):
                r.say(f"  stopped at {res['stopped_at']}: {res.get('why')}")
            checks["the whole chain ran"] = rc.get("status") == "done" and not res.get("stopped_at") and \
                all(x.get("status") == "done" for x in ran) and len(ran) >= 10
            g = res.get("gate") or {}
            r.say(f"  gate: {g.get('state')}; likeness {json.dumps(g.get('likeness'))}")
            checks["gate measured, waits for a look"] = g.get("state") == "waiting for a look"
            lk = g.get("likeness") or {}
            checks["likeness found in the engine's front still"] = bool(lk.get("found"))

            mark = g.get("landmark_mark") or 0.05
            checks[f"landmark error under the mark ({mark})"] = bool(lk.get("found")) and lk.get("error_mean", 9) <= mark

            stills = g.get("stills") or []
            by_name = {p.rsplit("/", 1)[-1].rsplit(".", 1)[0]: p for p in stills}
            seen = 0
            for nm in LOOK_AT:
                if nm in by_name:
                    _, imgs = await tool("polysmith_pictures", {"path": by_name[nm], "max_side": 1920}, nm)
                    seen += len(imgs)
            checks["the stills the look needs, seen"] = seen >= len(LOOK_AT) - 1
            checks["head on its body under the game's light"] = "on_body_close" in by_name

            ex, _ = await call("head.export", {"asset": aid})
            exr = ex.get("result") or {}
            checks["close-up head exported, ARKit and visemes"] = ex.get("status") == "done" and \
                (exr.get("meshes") or {}).get("Head", {}).get("shapes", 0) >= 66
    return checks


def main() -> int:
    paths.apply_env()
    p = paths.local() / "head_subject.json"
    with log.run("phase2_test", sys.argv, who=WHO) as r:
        if not p.is_file():
            r.say(f"No subject named: write {p} with the likeness target, the portrait and the body")
            r.result({"ok": False})
            return 1
        s = json.loads(p.read_text(encoding="utf-8"))
        try:
            checks = asyncio.run(_go(r, s))
        except Exception as e:  # noqa: BLE001
            import traceback
            r.detail(traceback.format_exc())
            r.say(f"The test stopped: {type(e).__name__}: {e}")
            checks = {"finished": False}
        r.say("")
        r.say("== Phase 2, from the connector alone ==")
        bad = 0
        for k, v in checks.items():
            if k == "asset":
                continue
            r.say(f"  {'PASS' if v else 'FAIL'}  {k}")
            bad += 0 if v else 1
        r.say("The look is not a number: judge the stills (pictures\\ in this run's folder) with gate.result.")
        r.say(f"The asset: work\\{checks.get('asset', '?')}   This run: {r.folder}")
        r.say("All the measured checks passed." if not bad else f"{bad} check(s) did not pass.")
        r.result({"checks": checks, "ok": not bad})
        return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
