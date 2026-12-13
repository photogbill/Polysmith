"""Build 2d: what skull_2d.bat made. Lists the runs started since a stamp (logs/runs) and, for each subject, its head
asset's newest head.fit (with D1's numbers before and after the skull was drawn in) and its newest hair asset's newest
gate run, and writes the list to local/run/skull_2d_last.json so the session finds them without asking.

    python -m polysmith.head.skull_runs <stamp YYYYMMDD-HHMMSS>
    python -m polysmith.head.skull_runs --stamp      prints the stamp of now (the .bat keeps it)
"""
from __future__ import annotations

import json
import re
import sys

from .. import paths, store


def main(argv: list[str]) -> int:
    if argv[:1] == ["--stamp"]:
        from datetime import datetime
        print(f"{datetime.now():%Y%m%d-%H%M%S}")
        return 0
    paths.apply_env()
    since = argv[0] if argv else ""
    runs = sorted(p.name for p in (paths.root() / "logs" / "runs").iterdir() if p.is_dir() and p.name >= since)
    subs = {"first": json.loads((paths.local() / "head_subject.json").read_text(encoding="utf-8")).get("name")}
    p = paths.local() / "hair_subjects.json"
    if p.is_file():
        subs.update({k: v["head"] for k, v in json.loads(p.read_text(encoding="utf-8")).items() if not k.startswith("_")})
    out = {"since": since, "runs": runs, "subjects": {}}
    for name, head in subs.items():
        row = {"head": head}
        try:
            rec = store.load(head)
            fits = [s for s in store.live_stages(rec) if s["op"] == "head.fit"]
            if fits:
                d = store.stage_dir(rec, fits[-1])
                row["fit_stage"] = d.name
                fj = d / "fit.json"
                if fj.is_file():
                    u = json.loads(fj.read_text(encoding="utf-8")).get("under_hair") or {}
                    row["under_share"] = [(u.get("before") or {}).get("under_share"), (u.get("after") or {}).get("under_share")]
        except Exception as e:  # noqa: BLE001
            row["error"] = str(e)
        hs = sorted((a for a in store.all_ids() if re.fullmatch("hair_" + re.escape(head) + r"(_\d+)?", a)),
                    key=lambda a: store.load(a).get("created", ""))
        if hs:
            row["hair_asset"] = hs[-1]
            g = paths.root() / "work" / hs[-1] / "gate"
            gates = sorted(x.name for x in g.iterdir() if x.is_dir()) if g.is_dir() else []
            row["gate"] = gates[-1] if gates else None
        out["subjects"][name] = row
        print(f"{name}: {json.dumps(row)}")
    print("runs since", since, ":", " ".join(runs) or "none")
    dst = paths.ensure(paths.local() / "run") / "skull_2d_last.json"
    dst.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("written:", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
