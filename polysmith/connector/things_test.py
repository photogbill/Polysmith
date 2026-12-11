"""Phase 5's test on this computer's real Blender and game engine, from the connector alone (things_test.bat). It starts
the connector as the assistant's app does and talks to it with the MCP library's own client:

  for each model named in local\\test_things.json (a chair, a vehicle, a building piece RPG_Forge made):
    forge.take (its real size and provenance from the forge's .prov.json; read only on the forge's side)
    recipe.run prop_finish: mend, tidy (Blender), measure, uv when shattered, levels (Blender's Decimate where
               meshoptimizer is not installed), collision, the gate (the engine: turntable, scale figure, moving light,
               every level, the collision over it)
    a clay look from three-quarter
  and the chair once more at the hero finish (prop_hero: retopology in Blender, uv, bake; no ComfyUI job: texture_up is
  skipped), up to its gate.

local\\test_things.json (never pushed): {"chair": "<.glb>", "vehicle": "<.glb>", "piece": "<.glb>"}

Nothing is sent to a ComfyUI. Each asset's name starts thing_. Every answer and every picture is kept in
logs\\runs\\<stamp>_things_test\\; the gate's stills are in each asset's work\\<id>\\gate\\ folder. The gate's look (pass or
fail) is the assistant's, through gate.result, after this has run.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time

from .. import log, paths
from .phase1_test import _content, _json_first

WHO = "phase 5 test"
TIERS = {"chair": "named", "vehicle": "named", "piece": "named"}


async def _go(r, cfg: dict, only: list[str]) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(paths.ROOT)
    params = StdioServerParameters(command=sys.executable, args=["-m", "polysmith.connector"], env=env, cwd=str(paths.ROOT))
    checks: dict = {}
    shown = r.folder / "pictures"
    shown.mkdir(exist_ok=True)
    assets = {}
    async with stdio_client(params) as (rd, wr):
        async with ClientSession(rd, wr) as s:
            await s.initialize()

            async def tool(name, args, tag=""):
                t0 = time.time()
                res = await s.call_tool(name, args)
                text, imgs = _content(res)
                (r.folder / f"{len(list(r.folder.glob('*.txt'))):02d}_{name}_{tag}.txt").write_text(text, encoding="utf-8")
                for i, b in enumerate(imgs):
                    (shown / f"{tag}_{i}.jpg").write_bytes(b)
                r.say(f"{name} {tag}: {time.time() - t0:.1f} s")
                return _json_first(text), imgs

            async def call(op, inp, tag, minutes=45):
                ans, imgs = await tool("polysmith_call", {"op": op, "input": inp, "who": WHO}, tag)
                if ans.get("status") == "running":
                    jid = ans["job"]
                    t0 = time.time()
                    while time.time() - t0 < minutes * 60:
                        ans, imgs = await tool("polysmith_wait", {"job_id": jid}, f"{tag}_wait")
                        if ans.get("state") in ("done", "failed"):
                            break
                        if "state" not in ans:          # the wait itself failed: say so, do not spin
                            r.say(f"  {op}: the wait failed - {str(ans)[:300]}")
                            break
                    ans = ans.get("answer") or ans
                r.detail(f"{op} {tag}: {json.dumps(ans)[:4000]}")
                if ans.get("status") != "done":
                    r.say(f"  {op}: {ans.get('status')} - {str(ans.get('message', ''))[:800]}")
                return ans, imgs

            names = [k for k in ("chair", "vehicle", "piece") if cfg.get(k) and (not only or k in only)]
            if not only:
                checks["three models named"] = len(names) == 3
            for k in names:
                a, _ = await call("forge.take", {"file": cfg[k], "tier": TIERS[k], "name": f"thing_{k}",
                                                 "kind": "piece" if k == "piece" else ("vehicle" if k == "vehicle" else "")},
                                  f"{k}_take")
                checks[f"{k}: taken in"] = a.get("status") == "done"
                if a.get("status") != "done":
                    continue
                aid = a["result"]["asset"]
                assets[k] = aid
                r.say(f"  {k}: {aid}, real size {a['result']['real_size_m']}, as given {a['result']['size_m_as_given']}")
                rr, _ = await call("recipe.run", {"recipe": "prop_finish", "asset": aid}, f"{k}_finish")
                res = rr.get("result") or {}
                for st in res.get("steps") or []:
                    r.say(f"    {st.get('op')}: " + ", ".join(f"{x}={st[x]}" for x in st if x != "op"))
                checks[f"{k}: finished up to the gate"] = res.get("stopped_at") == "gate.run" and \
                    res.get("state") in ("waiting for a look", "failed")
                checks[f"{k}: the gate's measurements pass"] = res.get("state") == "waiting for a look"
                if res.get("stopped_at") != "gate.run":
                    r.say(f"    stopped at {res.get('stopped_at')}: {res.get('why')}")
                g, _ = await call("asset.get", {"asset": aid}, f"{k}_get")
                st = ((g.get("result") or {}).get("gate") or {})
                r.say(f"    gate: {st.get('state')} (run {st.get('run')})")
                lk, imgs = await tool("polysmith_look", {"asset": aid, "view": "three_quarter", "shading": "clay"},
                                      f"{k}_clay")
                checks[f"{k}: looked at"] = lk.get("status") == "done" and len(imgs) == 1
            if cfg.get("chair") and (not only or "hero" in only):
                a, _ = await call("forge.take", {"file": cfg["chair"], "tier": "principal", "name": "thing_chair_hero"},
                                  "hero_take")
                if a.get("status") == "done":
                    aid = a["result"]["asset"]
                    assets["chair_hero"] = aid
                    rr, _ = await call("recipe.run", {"recipe": "prop_hero", "asset": aid,
                                                      "options": {"skip": ["mesh.texture_up"]}}, "hero_finish", minutes=60)
                    res = rr.get("result") or {}
                    for st in res.get("steps") or []:
                        r.say(f"    {st.get('op')}: " + ", ".join(f"{x}={st[x]}" for x in st if x != "op"))
                    checks["chair (hero): retopology, uv and bake up to the gate"] = res.get("stopped_at") == "gate.run"
                    lk, imgs = await tool("polysmith_look", {"asset": aid, "view": "three_quarter", "shading": "wire"},
                                          "hero_wire")
                    lk, imgs = await tool("polysmith_look", {"asset": aid, "view": "three_quarter", "shading": "textured"},
                                          "hero_textured")
    checks["_assets"] = assets
    return checks


def main() -> int:
    paths.apply_env()
    cfg_p = paths.local() / "test_things.json"
    with log.run("things_test", sys.argv, who=WHO) as r:
        if not cfg_p.is_file():
            r.say(f"No test models named: write {cfg_p} as "
                  '{"chair": "<.glb>", "vehicle": "<.glb>", "piece": "<.glb>"} (models RPG_Forge made)')
            r.result({"ok": False})
            return 1
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        try:
            only = [a for a in sys.argv[1:] if a in ("chair", "vehicle", "piece", "hero")]
            if only:
                r.say("only: " + ", ".join(only))
            checks = asyncio.run(_go(r, cfg, only))
        except Exception as e:  # noqa: BLE001
            import traceback
            r.detail(traceback.format_exc())
            r.say(f"The test stopped: {type(e).__name__}: {e}")
            checks = {"finished": False}
        assets = checks.pop("_assets", {})
        r.say("")
        r.say("== Phase 5, the object lane, from the connector alone ==")
        bad = 0
        for k, v in checks.items():
            r.say(f"  {'PASS' if v else 'FAIL'}  {k}")
            bad += 0 if v else 1
        listed = ", ".join(k + " = work\\" + v for k, v in assets.items())
        r.say("Assets: " + listed)
        r.say(f"This run: {r.folder}")
        r.say("All passed." if not bad else f"{bad} check(s) did not pass.")
        r.result({"checks": checks, "assets": assets, "ok": not bad})
        return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
