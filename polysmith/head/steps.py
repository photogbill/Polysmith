"""Phase 2's steps on this computer's real subject, one or more at a time, through the same operations the connector
calls (ops.handle). Used by head_steps.bat while the head stages are built and tuned; the test of the whole chain from
the connector alone is phase2_test.bat.

    python -m polysmith.head.steps landmarks [fit bake ...]   run those steps on the subject in local/head_subject.json
    python -m polysmith.head.steps new                        (re)make the subject's asset (a new id; the old one stays)

The subject (local/head_subject.json, this computer only, never pushed):
    {"name": "head_subject1", "target": "...glb", "portrait": "...png", "body": "...glb", "body_height_m": 1.73}
Every step's answer, and every picture it names, is kept in the run's folder under logs/runs/.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from .. import log, ops, paths, store

WHO = "head_steps.bat"
STEPS = {
    "landmarks": ("head.landmarks", {}),
    "fit": ("head.fit", {}),
    "delight": ("head.delight", {}),
    "bake": ("head.bake", {}),
    "skin": ("head.skin_detail", {}),
    "eyes": ("head.eyes", {}),
    "mouth": ("head.mouth", {}),
    "shapes": ("head.shapes", {}),
    "lod": ("head.lod", {}),
    "export": ("head.export", {}),
    "join": ("head.join", {}),
    "gate": ("head.gate", {}),
}


def subject() -> dict:
    p = paths.local() / "head_subject.json"
    if not p.is_file():
        raise SystemExit(f"{p} is missing: it names the test subject's target model, portrait and body")
    return json.loads(p.read_text(encoding="utf-8"))


def asset_id(s: dict, make: bool, r, template: str = "ict") -> str:
    """The subject's asset: the newest asset of its name, or a new one. MakeHuman's head is its own asset, the name
    with _mh after it, so the two templates are judged side by side on the same portrait."""
    name = (s.get("name") or "head_subject1") + ("" if template == "ict" else "_mh")
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: store.load(a).get("created", ""))
    if have and not make:
        return have[-1]
    ans = ops.handle({"op": "head.new", "who": WHO, "input": {"name": name, "target": s["target"], "portrait": s["portrait"],
                                                              "body": s.get("body") or "", "tier": s.get("tier") or "principal",
                                                              "template": template, "test_only": True}}, inline=True)
    r.say("head.new: " + json.dumps(ans, default=str)[:1500])
    if ans.get("status") != "done":
        raise SystemExit("head.new failed: " + str(ans.get("message")))
    return ans["result"]["asset"]


def _keep_pictures(ans, dest: Path) -> None:
    """Copy every picture an answer names into the run's folder, so one folder holds the whole look."""
    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from walk(v)
        elif isinstance(x, list):
            for v in x:
                yield from walk(v)
        elif isinstance(x, str) and x.lower().endswith((".png", ".jpg")):
            yield x
    for rel in walk(ans):
        p = paths.root() / rel
        if p.is_file():
            t = dest / rel.replace("/", "__")
            try:
                shutil.copyfile(p, t)
            except OSError:
                pass


def main(argv: list[str]) -> int:
    paths.apply_env()
    want = [a for a in argv if not a.startswith("-")] or ["landmarks"]
    ok = False
    with log.run("head_steps", argv, who=WHO) as r:
        s = subject()
        tpl = "makehuman" if "mh" in want else "ict"
        aid = asset_id(s, "new" in want, r, tpl)
        r.say(f"subject asset: {aid}")
        ok = True
        for w in want:
            if w in ("new", "mh"):
                continue
            if w not in STEPS:
                r.say(f"no step {w!r}; the steps are {', '.join(STEPS)}")
                ok = False
                break
            name, extra = STEPS[w]
            inp = {"asset": aid, **extra}
            if w == "join":
                inp["body_height_m"] = s.get("body_height_m")
            r.say(f"--- {name}")
            ans = ops.handle({"op": name, "who": WHO, "input": inp}, inline=True)
            (Path(r.folder) / f"{w}.json").write_text(json.dumps(ans, indent=1, default=str), encoding="utf-8")
            _keep_pictures(ans, Path(r.folder))
            r.say(json.dumps(ans, default=str)[:4000])
            if ans.get("status") != "done":
                ok = False
                r.say(f"{name} did not finish: {ans.get('message')}")
                break
        r.result({"ok": ok, "asset": aid, "steps": want})
        r.say("ALL STEPS DONE" if ok else "STOPPED (see above)")
        r.say(f"The whole run: {r.folder}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
