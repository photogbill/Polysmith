"""Phase 3's steps on this computer's real subject, through the same operations the connector calls (ops.handle). Used by
hair_steps.bat while the hair lab is built and tuned.

    python -m polysmith.hair.steps                      the steps a build's own shell cannot do: curves gate
    python -m polysmith.hair.steps split shell ...      those steps, in order
    python -m polysmith.hair.steps new split ...        a fresh hair asset first (the old one stays)

Steps: split shell flow flowedit field strands curves cards bones tiles tilesboth look gate numbers fallback
fallbackfit route recipe; and, on the head asset
itself, landmarks fit (head.landmarks and head.fit, which a hair asset needs first).

    python -m polysmith.hair.steps subject=<name> ...   another subject, named in local/hair_subjects.json (this computer
                                                        only): {"<name>": {"head": "<head asset id>"}} 'flowedit' is hair.flow
with the picture.edit ability (six jobs on the card, one at a time, only when it is free). The subject is the head named
in local/head_subject.json (its asset must have had head.fit). Every answer and picture lands in the run's folder.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .. import log, ops, paths, store
from ..head.steps import _keep_pictures, subject

WHO = "hair_steps.bat"
STEPS = {
    "split": ("hair.split", {}), "shell": ("hair.shell", {}), "flow": ("hair.flow", {}),
    "flowedit": ("hair.flow", {"source": "both"}), "field": ("hair.field", {}), "strands": ("hair.strands", {}),
    "curves": ("hair.curves", {}), "cards": ("hair.cards", {}), "bones": ("hair.bones", {}), "gate": ("hair.gate", {}),
    "numbers": ("hair.gate", {"numbers_only": True}), "fallback": ("hair.fallback", {}), "route": ("hair.route", {}),
    "fallbackfit": ("hair.fallback", {"fit": "outline"}), "tiles": ("hair.tiles", {"source": "blender"}),
    "tilesboth": ("hair.tiles", {"source": "both"}), "look": ("hair.look", {}), "recipe": ("recipe.hair", {"mend": True}),
    "gatebefore": ("hair.gate", {"stage": "bones"}),
    # build R: the gate with a head that has no skin yet drawn in the subject's measured skin tone (said so); the full
    # groom of a principal person (twice the tier's strands)
    "gateflat": ("hair.gate", {"flat_skin_tone": True}), "groom": ("hair.strands", {"seeds": 6000}),
}
HEAD_STEPS = {"landmarks": "head.landmarks", "fit": "head.fit"}
CHAIN = ["split", "shell", "flow", "field", "strands", "cards", "bones"]
NEEDS = {"gateflat": "bones", "groom": "field", "shell": "split", "flow": "split", "field": "shell", "strands": "field", "curves": "strands",
         "cards": "strands", "bones": "cards", "gate": "bones", "numbers": "bones", "route": "strands",
         "fallbackfit": "strands", "tiles": "cards", "tilesboth": "cards", "look": "bones", "gatebefore": "bones"}


def _has(aid: str, op: str) -> bool:
    try:
        rec = store.load(aid)
    except Exception:
        return False
    return any(st.get("op") == op for st in rec.get("stages") or [])


def fill_in(want: list[str], aid: str | None, head_id: str) -> tuple[list[str], list[str]]:
    """Steps that cannot run yet bring the ones they wait on: a head with no head.fit gets landmarks and fit first; a
    step whose input stage is missing gets the chain from the first missing stage. Returns (steps, what was added)."""
    added = []
    hair_steps = [w for w in want if w not in HEAD_STEPS]
    if hair_steps and not _has(head_id, "head.fit") and "fit" not in want:
        want = [w for w in ("landmarks", "fit") if w not in want] + want
        added += ["landmarks", "fit"]
    first_missing = None
    for w in ([] if "recipe" in want else hair_steps):          # recipe.hair runs the chain itself
        need = NEEDS.get(w)
        while need and need not in want[:want.index(w)] and not (aid and _has(aid, STEPS[need][0])):
            first_missing = need if first_missing is None or CHAIN.index(need) < CHAIN.index(first_missing) else first_missing
            need = NEEDS.get(need)
    if first_missing:
        start = CHAIN.index(first_missing)
        last = max(CHAIN.index(w) if w in CHAIN else CHAIN.index(NEEDS[w]) for w in hair_steps if w in CHAIN or w in NEEDS)
        extra = [c for c in CHAIN[start:last + 1] if c not in want]
        i = min(want.index(w) for w in hair_steps)
        want = want[:i] + extra + [w for w in want[i:] if w not in extra]
        added += extra
    return want, added


def head_asset(s: dict) -> str:
    head = s.get("head") or s.get("name") or "head_subject1"
    heads = sorted([a for a in store.all_ids() if a == head or re.fullmatch(re.escape(head) + r"_\d+", a)],
                   key=lambda a: store.load(a).get("created", ""))
    if not heads:
        raise SystemExit(f"no head asset named {head}: run head_steps.bat first")
    return heads[-1]


def hair_asset(s: dict, make: bool, r) -> str:
    heads = [head_asset(s)]
    name = f"hair_{heads[-1]}"
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: store.load(a).get("created", ""))
    if have and not make:
        return have[-1]
    ans = ops.handle({"op": "hair.new", "who": WHO, "input": {"head": heads[-1]}}, inline=True)
    r.say("hair.new: " + json.dumps(ans, default=str)[:1500])
    if ans.get("status") != "done":
        raise SystemExit("hair.new failed: " + str(ans.get("message")))
    return ans["result"]["asset"]


def main(argv: list[str]) -> int:
    paths.apply_env()
    opts = dict(a.split("=", 1) for a in argv if "=" in a)
    want = [a for a in argv if not a.startswith("-") and "=" not in a] or ["curves", "gate"]
    ok = True
    with log.run("hair_steps", argv, who=WHO) as r:
        if opts.get("subject"):
            p = paths.local() / "hair_subjects.json"
            subs = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
            if opts["subject"] not in subs:
                raise SystemExit(f"no subject {opts['subject']!r} in {p}")
            s = subs[opts["subject"]]
        else:
            s = subject()
        hid0 = head_asset(s)
        name0 = f"hair_{hid0}"
        have0 = sorted([a for a in store.all_ids() if a == name0 or re.fullmatch(re.escape(name0) + r"_\d+", a)],
                       key=lambda a: store.load(a).get("created", ""))
        want, added = fill_in(want, None if ("new" in want or not have0) else have0[-1], hid0)
        if added:
            r.say(f"added the steps these wait on: {' '.join(added)}  ->  running: {' '.join(want)}")
        for w in [x for x in want if x in HEAD_STEPS]:
            hid = head_asset(s)
            r.say(f"--- {HEAD_STEPS[w]} on {hid}")
            ans = ops.handle({"op": HEAD_STEPS[w], "who": WHO, "input": {"asset": hid}}, inline=True)
            (Path(r.folder) / f"{w}.json").write_text(json.dumps(ans, indent=1, default=str), encoding="utf-8")
            _keep_pictures(ans, Path(r.folder))
            r.say(json.dumps(ans, default=str)[:3000])
            if ans.get("status") != "done":
                r.say(f"{HEAD_STEPS[w]} did not finish: {ans.get('message')}")
                r.result({"ok": False})
                return 1
        want = [x for x in want if x not in HEAD_STEPS]
        if not want:
            r.say("ALL STEPS DONE")
            r.result({"ok": True})
            return 0
        aid = hair_asset(s, "new" in want, r)
        r.say(f"hair asset: {aid}")
        for w in want:
            if w == "new":
                continue
            if w not in STEPS:
                r.say(f"no step {w!r}; the steps are {', '.join(STEPS)}")
                ok = False
                break
            name, extra = STEPS[w]
            r.say(f"--- {name} {json.dumps(extra) if extra else ''}")
            ans = ops.handle({"op": name, "who": WHO, "input": {"asset": aid, **extra}}, inline=True)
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
