"""Phase 4 on this computer's real files, Blender and game engine, from the connector alone (phase4_test.bat). It starts
the connector exactly as the assistant's app does (stdio) and talks to it with the MCP library's own client.

  1. a fresh person asset from the picked subject's body (local\\head_subject.json: its "body"; its "name" is the head asset)
  2. recipe.person_principal: hands.graft, hands.poses, body.join_head (the subject's head asset), body.weights,
     body.correctives, body.motions, body.lod, hands.gate, body.gate
  3. the stills the looks are judged on, seen through polysmith_pictures
  4. with "rig": the rigger comparison (Make-It-Animatable and UniRig on the rigging ComfyUI; sent only because the .bat
     asked and was answered Y) - the subject's own rig is the third entry
  5. with "cloth": a second test asset from local\\cloth_subject.json (a rigged body and a garment made apart): the
     garment hung on it (body.wear), simulated over one motion and baked into bones (body.bake_sim; Dem Bones must be
     built: build_dembones.bat), then the body set's walk stills

Checks at the end say what the numbers say; the looks (gate.result) are given by whoever looks at the stills.
Everything the connector answered, and every picture, is kept in logs\\runs\\<stamp>_phase4_test\\.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time

from .. import log, paths

WHO = "phase 4 test"
LOOK_HANDS = ["fist_left_back", "fist_right_palm", "point_left_back", "grip_medium_right_back", "spread_left_palm",
              "walk_relaxed_25"]
LOOK_BODY = ["a_pose_front", "deep_squat_three_quarter", "arms_up_front", "twist_front", "sit_three_quarter",
             "elbow_close", "knee_close", "shoulder_close", "forearm_twist_close", "walk_3", "run_3", "moving_light_160"]


async def _go(r, s: dict, args: list) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from ..connector.phase1_test import _content, _json_first
    env = paths.env_for_children()
    env["PYTHONPATH"] = str(paths.ROOT)
    params = StdioServerParameters(command=sys.executable, args=["-m", "polysmith.connector"], env=env, cwd=str(paths.ROOT))
    checks: dict = {}
    shown = r.folder / "pictures"
    shown.mkdir(exist_ok=True)
    async with stdio_client(params) as (rd, wr):
        async with ClientSession(rd, wr) as ses:
            await ses.initialize()

            async def tool(name, a, tag=""):
                t0 = time.time()
                res = await ses.call_tool(name, a)
                text, imgs = _content(res)
                (r.folder / f"{len(list(r.folder.glob('*.txt'))):02d}_{name}_{tag}.txt").write_text(text, encoding="utf-8")
                for i, b in enumerate(imgs):
                    (shown / f"{name}_{tag}_{i}.jpg").write_bytes(b)
                r.say(f"{name} {tag}: {len(text)} characters, {len(imgs)} picture(s), {time.time() - t0:.1f} s")
                return _json_first(text), imgs

            async def call(op, inp, tag="", waits=120):
                ans, imgs = await tool("polysmith_call", {"op": op, "input": inp, "who": WHO}, tag or op)
                if ans.get("status") == "running":
                    jid = ans["job"]
                    for _ in range(waits):
                        ans, imgs = await tool("polysmith_wait", {"job_id": jid}, f"{op}_wait")
                        if ans.get("state") in ("done", "failed"):
                            break
                    ans = ans.get("answer") or ans
                r.detail(f"{op}: {json.dumps(ans)[:8000]}")
                if ans.get("status") != "done":
                    r.say(f"  {op}: {ans.get('status')} - {str(ans.get('message', ''))[:800]}")
                return ans, imgs

            a, _ = await call("body.new", {"file": s["body"], "name": "person_p4test", "height_m": s.get("body_height_m"),
                                           "tier": "principal", "head_asset": s.get("name") or "", "test_only": True})
            checks["person asset made"] = a.get("status") == "done"
            if not checks["person asset made"]:
                return checks
            aid = a["result"]["asset"]
            checks["asset"] = aid
            rc, _ = await call("recipe.person_principal", {"asset": aid}, waits=240)
            res = rc.get("result") or {}
            for st in res.get("steps") or []:
                r.say(f"  {st['op']}: {st.get('state') or st.get('stage') or st.get('skipped') or st.get('refused')}")
            if res.get("stopped_at"):
                r.say(f"  stopped at {res['stopped_at']}: {res.get('why')}")
            steps = {x["op"]: x for x in res.get("steps") or []}
            for o in ("hands.graft", "hands.poses", "body.join_head", "body.weights", "body.correctives", "body.motions",
                      "body.lod"):
                checks[f"{o} made its stage"] = bool((steps.get(o) or {}).get("stage"))
            for g in ("hands.gate", "body.gate"):
                st = steps.get(g) or {}
                checks[f"{g}: measured, waits for a look"] = st.get("state") == "waiting for a look"
                if st.get("fails"):
                    r.say(f"  {g} measurement fails: {st['fails']}")
            # the stills
            seen = 0
            for g, names in (("hands", LOOK_HANDS), ("body", LOOK_BODY)):
                run = (steps.get(f"{g}.gate") or {}).get("run")
                if not run:
                    continue
                folder = paths.work() / aid / "gate" / run
                for nm in names:
                    p = folder / f"{nm}.png"
                    if p.is_file():
                        _, imgs = await tool("polysmith_pictures", {"path": str(p), "max_side": 1280}, nm)
                        seen += len(imgs)
            checks["the stills the looks need, seen"] = seen >= len(LOOK_HANDS) + len(LOOK_BODY) - 3
            if "rig" in args:
                files = {}
                for rg in ("mia", "unirig"):
                    rr, _ = await call("body.rig", {"asset": aid, "route": "comfy", "rigger": rg, "send": True}, waits=120)
                    if rr.get("status") == "done":
                        files[rg] = str(paths.work() / aid / "stages" / rr["result"]["stage"] / "rigged.glb")
                files["as_rigged"] = s["body"]
                if len(files) > 1:
                    cr, _ = await call("body.rig_compare", {"asset": aid, "files": files})
                    checks["rigger comparison measured"] = cr.get("status") == "done"
                    r.say(f"  rigger comparison: {json.dumps((cr.get('result') or {}).get('table'))[:2000]}")
                    r.say(f"  best: {(cr.get('result') or {}).get('best')}")
            if "cloth" in args:
                cp = paths.local() / "cloth_subject.json"
                c = json.loads(cp.read_text(encoding="utf-8")) if cp.is_file() else {}
                if not c.get("body") or not c.get("garment"):
                    r.say(f"  baked cloth: {cp} does not name a body and a garment")
                    checks["baked cloth"] = False
                else:
                    a2, _ = await call("body.new", {"file": c["body"], "name": "cloth_p4test", "tier": "principal",
                                                    "height_m": c.get("height_m"), "test_only": True})
                    cid = (a2.get("result") or {}).get("asset")
                    w, _ = await call("body.wear", {"asset": cid, "file": c["garment"], "name": c.get("name") or "cape"})
                    checks["garment hung on the body"] = w.get("status") == "done"
                    r.say(f"  garment: {json.dumps(w.get('result') or w)[:600]}")
                    if checks["garment hung on the body"]:
                        bs, _ = await call("body.bake_sim", {"asset": cid, "clip": c.get("clip") or "Walk_Loop",
                                                             "region": {"mesh": c.get("name") or "cape"},
                                                             "bones": int(c.get("bones") or 8)}, waits=360)
                        checks["baked cloth"] = bs.get("status") == "done"
                        r.say(f"  baked cloth: {json.dumps(bs.get('result') or bs)[:1500]}")
                        if checks["baked cloth"]:
                            g, _ = await call("body.gate", {"asset": cid}, waits=120)
                            run = (g.get("result") or {}).get("run")
                            for nm in ("walk_1", "walk_3", "walk_5", "moving_light_160"):
                                p_ = paths.work() / cid / "gate" / str(run) / f"{nm}.png"
                                if p_.is_file():
                                    await tool("polysmith_pictures", {"path": str(p_), "max_side": 1280}, f"cloth_{nm}")
    return checks


def main() -> int:
    paths.apply_env()
    p = paths.local() / "head_subject.json"
    args = sys.argv[1:]
    with log.run("phase4_test", sys.argv, who=WHO) as r:
        if not p.is_file():
            r.say(f"No subject named: {p} names the body (and its head asset)")
            r.result({"ok": False})
            return 1
        s = json.loads(p.read_text(encoding="utf-8"))
        try:
            checks = asyncio.run(_go(r, s, args))
        except Exception as e:  # noqa: BLE001
            import traceback
            r.detail(traceback.format_exc())
            r.say(f"The test stopped: {type(e).__name__}: {e}")
            checks = {"finished": False}
        r.say("")
        r.say("== Phase 4, from the connector alone ==")
        bad = 0
        for k, v in checks.items():
            if k == "asset":
                continue
            r.say(f"  {'PASS' if v else 'FAIL'}  {k}")
            bad += 0 if v else 1
        r.say("The looks are not numbers: judge the stills (pictures\\ in this run's folder) with gate.result.")
        r.say(f"The asset: work\\{checks.get('asset', '?')}   This run: {r.folder}")
        r.say("All the measured checks passed." if not bad else f"{bad} check(s) did not pass.")
        r.result({"checks": checks, "ok": not bad})
        return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
