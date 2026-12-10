"""Polysmith from the command line (each .bat calls one of these).

    python -m polysmith doctor [--pretend-missing a,b] [--json]   everything checked, with the fix for each gap
    python -m polysmith comfy find                               every ComfyUI that answers, and what it is
    python -m polysmith comfy check [--pretend-missing a,b]      abilities: ready, nearly (the gap), not here
    python -m polysmith comfy models                             every model file the shipped workflows need
    python -m polysmith lock-test [--lock f] [--watch 120]       the card lock against the program that shares it
    python -m polysmith licence list | unread | check <key ...>  the licence ledger
    python -m polysmith fetch [templates|licences|all] [--only name] [--limit-seconds n]
    python -m polysmith settings                                 this computer's settings, as Polysmith reads them
"""
from __future__ import annotations

import json
import sys

from . import paths


def main(argv=None) -> int:
    paths.apply_env()
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = a[0], a[1:]
    if cmd == "doctor":
        from . import doctor
        return doctor.run(rest)
    if cmd == "lock-test":
        from . import locktest
        return locktest.run(rest)
    if cmd == "settings":
        from . import settings
        print(json.dumps(settings.load(), indent=2))
        return 0
    if cmd == "comfy":
        from . import log, settings
        from .comfy import connections
        sub = rest[0] if rest else "check"
        with log.run("comfy_" + sub, a) as r:
            s = settings.load()
            if sub == "find":
                found = connections.find(s)
                for f in found:
                    r.say(f"{f['url']}: " + (f"ComfyUI {f.get('version')} on {f.get('gpu')}, {f.get('vram_gb')} GB" if f["up"]
                                            else "not answering"))
                r.result({"found": [{k: v for k, v in f.items() if k != "conn"} for f in found]})
                return 0
            if sub == "models":
                for m in connections.models_list(s):
                    r.say(f"{m['ability']:18} {m['name']:42} models/{m['folder']:20} {m['url']}")
                return 0
            pretend = set()
            if "--pretend-missing" in rest:
                i = rest.index("--pretend-missing") + 1
                pretend = (set(rest[i].split(",")) if i < len(rest) and not rest[i].startswith("--")
                           else {m["name"] for m in connections.models_list(s)})
            res = connections.check_all(s, pretend_missing=pretend)
            out = connections.summary_json(res)
            r.say(out)
            r.result(json.loads(out))
            return 0
    if cmd == "licence":
        from . import licences
        sub = rest[0] if rest else "list"
        led = licences.load()
        if sub == "list":
            for e in led["entries"]:
                ok = {True: "OK  ", False: "no  ", "unread": "??  "}.get(e["commercial_ok"], "    ")
                print(f"{ok}{e['key']:28} {e['licence'][:70]}")
            print(json.dumps(licences.summary(led), indent=1))
            return 0
        if sub == "unread":
            for e in licences.unread(led):
                print(f"{e['key']}: {e['name']} (phases {e.get('phases')}) - {e.get('note', '')}")
            return 0
        if sub == "check":
            res = licences.check(rest[1:], led)
            print(json.dumps(res, indent=1))
            return 0 if res["ok"] else 1
    if cmd == "fetch":
        from . import fetch, log
        what = rest[0] if rest and not rest[0].startswith("--") else "all"
        only = rest[rest.index("--only") + 1] if "--only" in rest else None
        limit = float(rest[rest.index("--limit-seconds") + 1]) if "--limit-seconds" in rest else None
        with log.run("fetch_" + what, a) as r:
            bad = 0
            results = {}
            if what in ("templates", "all"):
                for name in fetch.all_templates():
                    if only and name != only:
                        continue
                    r.say(f"== template: {name} ==")
                    res = fetch.fetch_template(name, say=r.say, limit_seconds=limit)
                    results[name] = res
                    r.say(f"   {res['fetched']} fetched, {res['already']} already there"
                          + (f", {len(res['failed'])} FAILED" if res["failed"] else "")
                          + (" - stopped early; run again to go on" if res.get("stopped_early") else ""))
                    for f in res["failed"]:
                        r.say("   ! " + f)
                    bad += len(res["failed"])
            if what in ("licences", "all") and not only:
                r.say("== licence pages and model cards ==")
                res = fetch.fetch_licence_pages(say=r.say)
                results["licence_pages"] = res
                r.say(f"   {res['fetched']} saved, {res['already']} already there"
                      + (f", {len(res['failed'])} FAILED" if res["failed"] else ""))
                for f in res["failed"]:
                    r.say("   ! " + f)
                bad += len(res["failed"])
            r.result({"results": results, "failed": bad})
            r.say("Done." if not bad else f"{bad} file(s) could not be fetched (listed above).")
            return 0 if not bad else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
