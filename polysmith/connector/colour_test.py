"""O15 and O16 on this computer, from the connector alone (colour_test.bat): the forge chair named in
local\\test_things.json taken in twice (thing_delight_chair, thing_repaint_chair), each put on one sheet (mesh.uv), then
mesh.delight on the first and mesh.repaint (with local\\test_things.json "repaint_picture") on the second, each followed
by the gate. Six small picture-edit jobs per model, one at a time, each sent only when the card lock and the art
ComfyUI's queue are free (otherwise it stops and says why). Every answer is kept in logs\\runs\\<stamp>_colour_test\\.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import sys
import time

from .. import log, paths
from .phase1_test import _content, _json_first

WHO = "phase 5 colour test"


async def _go(r, cfg: dict) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(paths.ROOT)
    params = StdioServerParameters(command=sys.executable, args=["-m", "polysmith.connector"], env=env, cwd=str(paths.ROOT))
    checks: dict = {}
    (r.folder / "pictures").mkdir(exist_ok=True)
    async with stdio_client(params) as (rd, wr):
        async with ClientSession(rd, wr) as s:
            await s.initialize()

            _n = itertools.count(len(list(r.folder.glob('*.txt'))))

            async def tool(name, args, tag):
                res = await s.call_tool(name, args)
                text, imgs = _content(res)
                (r.folder / f"{next(_n):02d}_{tag}.txt").write_text(text, encoding="utf-8")
                for i, b in enumerate(imgs):
                    (r.folder / "pictures" / f"{tag}_{i}.jpg").write_bytes(b)
                return _json_first(text), imgs

            async def call(op, inp, tag, minutes=60):
                ans, _ = await tool("polysmith_call", {"op": op, "input": inp, "who": WHO}, tag)
                if ans.get("status") == "running":
                    jid, t0 = ans["job"], time.time()
                    while time.time() - t0 < minutes * 60:
                        ans, _ = await tool("polysmith_wait", {"job_id": jid}, f"{tag}_wait")
                        if ans.get("state") in ("done", "failed"):
                            break
                        if "state" not in ans:          # the wait itself failed: say so, do not spin
                            r.say(f"  {op}: the wait failed - {str(ans)[:300]}")
                            break
                    ans = ans.get("answer") or ans
                r.detail(f"{op} {tag}: {json.dumps(ans)[:4000]}")
                if ans.get("status") != "done":
                    r.say(f"  {op}: {ans.get('status')} - {str(ans.get('message', ''))[:1200]}")
                return ans

            for name, op, extra in (("thing_delight_chair", "mesh.delight", {}),
                                    ("thing_repaint_chair", "mesh.repaint", {"picture": cfg.get("repaint_picture")})):
                only = [a.lower() for a in sys.argv[1:]]          # colour_test.bat delight | repaint: that one alone
                if only and not any(a in name for a in only):
                    continue
                if op == "mesh.repaint" and not cfg.get("repaint_picture"):
                    r.say("no repaint_picture in local\\test_things.json: repaint not run")
                    continue
                a = await call("forge.take", {"file": cfg["chair"], "name": name, "tier": "named"}, f"{name}_take")
                if a.get("status") != "done":
                    checks[f"{name}: taken in"] = False
                    continue
                aid = a["result"]["asset"]
                for step in ("mesh.tidy", "mesh.uv"):
                    st = await call(step, {"asset": aid}, f"{name}_{step}")
                    checks[f"{name}: {step}"] = st.get("status") == "done"
                c = await call(op, {"asset": aid, **extra}, f"{name}_{op}", minutes=90)
                ok = c.get("status") == "done"
                checks[f"{name}: {op}"] = ok
                if ok:
                    res = c["result"]
                    r.say(f"  {op}: {res['share_painted'] * 100:.0f}% of the texture painted; views: "
                          + ", ".join(f"{v['view']} {'used' if v.get('used') else 'NOT used'}" for v in res["views"]))
                    checks[f"{name}: at least four views used"] = sum(1 for v in res["views"] if v.get("used")) >= 4
                    g = await call("gate.run", {"asset": aid}, f"{name}_gate")
                    checks[f"{name}: through the gate's measurements"] = (g.get("result") or {}).get("state") == "waiting for a look"
                    await tool("polysmith_look", {"asset": aid, "view": "three_quarter", "shading": "textured"}, f"{name}_look")
    return checks


def main() -> int:
    paths.apply_env()
    cfg = json.loads((paths.local() / "test_things.json").read_text(encoding="utf-8"))
    with log.run("colour_test", sys.argv, who=WHO) as r:
        try:
            checks = asyncio.run(_go(r, cfg))
        except Exception as e:  # noqa: BLE001
            import traceback
            r.detail(traceback.format_exc())
            r.say(f"The test stopped: {type(e).__name__}: {e}")
            checks = {"finished": False}
        r.say("")
        r.say("== Phase 5, clean colour and repaint, from the connector alone ==")
        bad = 0
        for k, v in checks.items():
            r.say(f"  {'PASS' if v else 'FAIL'}  {k}")
            bad += 0 if v else 1
        r.say(f"This run: {r.folder}")
        r.result({"checks": checks, "ok": not bad})
        return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
