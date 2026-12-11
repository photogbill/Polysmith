"""One generation test job from the connector alone (gen_test.bat): the picture named in local\\test_things.json
("picture") to a model through generate.model (TRELLIS.2, the proven 1024 preset), sent only when the card lock is free and
the ComfyUI's queue is empty (it refuses instead of waiting). Then the model is finished up to the gate (prop_finish) and
looked at in clay. One job on the card; nothing is retried. Every answer is kept in logs\\runs\\<stamp>_gen_test\\.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time

from .. import log, paths
from .phase1_test import _content, _json_first

WHO = "phase 5 generation test"


async def _go(r, cfg: dict) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(paths.ROOT)
    params = StdioServerParameters(command=sys.executable, args=["-m", "polysmith.connector"], env=env, cwd=str(paths.ROOT))
    checks: dict = {}
    shown = r.folder / "pictures"
    shown.mkdir(exist_ok=True)
    async with stdio_client(params) as (rd, wr):
        async with ClientSession(rd, wr) as s:
            await s.initialize()

            async def tool(name, args, tag):
                res = await s.call_tool(name, args)
                text, imgs = _content(res)
                (r.folder / f"{len(list(r.folder.glob('*.txt'))):02d}_{tag}.txt").write_text(text, encoding="utf-8")
                for i, b in enumerate(imgs):
                    (shown / f"{tag}_{i}.jpg").write_bytes(b)
                return _json_first(text), imgs

            inp = {"picture": cfg["picture"], "name": "thing_gen_chair", "kind": "prop", "tier": "named",
                   "size": {"height": float(cfg.get("picture_height_m") or 0.8)}, "model": "trellis2", "preset": "1024",
                   "picture_note": "a picture RPG_Forge made (its own .json beside it names the picture model)"}
            dry, _ = await tool("polysmith_call", {"op": "generate.model", "input": inp, "who": WHO, "dry_run": True}, "dry")
            r.say(f"plan: {dry.get('would') or dry.get('message')}")
            first, _ = await tool("polysmith_call", {"op": "generate.model", "input": inp, "who": WHO}, "generate")
            global job
            job = first.get("job")
            if first.get("status") != "running":
                r.say(f"  generate.model: {first.get('status')} - {first.get('message')}")
                checks["generated"] = False
                return checks
            t0 = time.time()
            ans = first
            while time.time() - t0 < 60 * 60:
                ans, _ = await tool("polysmith_wait", {"job_id": job}, "generate_wait")
                if ans.get("state") in ("done", "failed"):
                    break
            ans = ans.get("answer") or ans
            r.detail(f"generate.model: {json.dumps(ans)[:4000]}")
            checks["generated"] = ans.get("status") == "done"
            if not checks["generated"]:
                r.say(f"  generate.model: {ans.get('status')} - {str(ans.get('message', ''))[:1500]}")
                return checks
            res = ans["result"]
            aid = res["asset"]
            r.say(f"  made {aid} in {res.get('seconds')} s; as made {res.get('size_m_as_made')}")
            checks["_asset"] = aid
            fin, _ = await tool("polysmith_call", {"op": "recipe.run", "input": {"recipe": "prop_finish", "asset": aid},
                                                   "who": WHO}, "finish")
            job = fin.get("job")
            t0 = time.time()
            while job and time.time() - t0 < 45 * 60:
                fin, _ = await tool("polysmith_wait", {"job_id": job}, "finish_wait")
                if fin.get("state") in ("done", "failed"):
                    break
            fin = fin.get("answer") or fin
            fr = fin.get("result") or {}
            for st in fr.get("steps") or []:
                r.say(f"    {st.get('op')}: " + ", ".join(f"{x}={st[x]}" for x in st if x != "op"))
            checks["finished up to the gate"] = fr.get("stopped_at") == "gate.run"
            if fr.get("stopped_at") != "gate.run":
                r.say(f"    stopped at {fr.get('stopped_at')}: {fr.get('why') or fin.get('message')}")
            lk, imgs = await tool("polysmith_look", {"asset": aid, "view": "three_quarter", "shading": "clay"}, "clay")
            checks["looked at"] = len(imgs) == 1
    return checks


job = None


def main() -> int:
    paths.apply_env()
    cfg = json.loads((paths.local() / "test_things.json").read_text(encoding="utf-8"))
    with log.run("gen_test", sys.argv, who=WHO) as r:
        if not cfg.get("picture"):
            r.say("local\\test_things.json names no \"picture\"")
            return 1
        try:
            checks = asyncio.run(_go(r, cfg))
        except Exception as e:  # noqa: BLE001
            import traceback
            r.detail(traceback.format_exc())
            r.say(f"The test stopped: {type(e).__name__}: {e}")
            checks = {"finished": False}
        aid = checks.pop("_asset", "")
        r.say("")
        r.say("== Phase 5, one generation job, from the connector alone ==")
        bad = 0
        for k, v in checks.items():
            r.say(f"  {'PASS' if v else 'FAIL'}  {k}")
            bad += 0 if v else 1
        r.say(f"Asset: work\\{aid}   This run: {r.folder}")
        r.result({"checks": checks, "asset": aid, "ok": not bad})
        return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
