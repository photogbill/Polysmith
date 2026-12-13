"""Phase 8's steps on this computer's real subject, through the same operations the connector calls (ops.handle). Used
by skin_steps.bat.

    python -m polysmith.skin.steps new                 a skin asset from the subject's newest head asset (it is only read)
    python -m polysmith.skin.steps source delight ...  those steps, in order, on the newest skin asset
    python -m polysmith.skin.steps all                 source delight pin tone base measure gate
    python -m polysmith.skin.steps all nogate          the same without the engine

The subject is local/head_subject.json (Phase 2's): its head asset is <name> (or <name>_mh with `mh`), its skin asset
<name>_skin. Every answer and every picture it names is kept in the run's folder under logs/runs/.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .. import log, ops, paths, store
from ..head.steps import _keep_pictures, subject

WHO = "skin_steps.bat"
STEPS = {"source": "skin.source", "delight": "skin.delight", "pin": "skin.pin", "tone": "skin.tone", "base": "skin.base",
         "measure": "skin.measure", "gate": "skin.gate"}
ALL = ["source", "delight", "pin", "tone", "base", "measure", "gate"]


def _newest(name: str) -> str | None:
    # by the number after the name (store.new_id counts up), not the record's clock: a record made on another
    # machine can carry another time zone's clock
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: int(a.rsplit("_", 1)[1]) if a != name else 1)
    return have[-1] if have else None


def main(argv: list[str]) -> int:
    paths.apply_env()
    want = [a for a in argv if not a.startswith("-")] or ["all"]
    ok = False
    with log.run("skin_steps", argv, who=WHO) as r:
        s = subject()
        head_name = (s.get("name") or "head_subject1") + ("_mh" if "mh" in want else "")
        skin_name = head_name + "_skin"
        if "all" in want:
            want = [w for w in want if w != "all"] + ALL
        if "nogate" in want:
            want = [w for w in want if w not in ("nogate", "gate")]
        aid = _newest(skin_name)
        if "new" in want or aid is None:
            src = _newest(head_name)
            if src is None:
                raise SystemExit(f"no head asset {head_name}: run head_steps.bat first")
            ans = ops.handle({"op": "skin.new", "who": WHO, "input": {"from": src, "name": skin_name}}, inline=True)
            r.say("skin.new: " + json.dumps(ans, default=str)[:1500])
            if ans.get("status") != "done":
                raise SystemExit("skin.new failed: " + str(ans.get("message")))
            aid = ans["result"]["asset"]
        r.say(f"skin asset: {aid}")
        ok = True
        for w in want:
            if w in ("new", "mh"):
                continue
            if w not in STEPS:
                r.say(f"no step {w!r}; the steps are new, {', '.join(STEPS)}, all, nogate")
                ok = False
                break
            name = STEPS[w]
            r.say(f"--- {name}")
            ans = ops.handle({"op": name, "who": WHO, "input": {"asset": aid}}, inline=True)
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
