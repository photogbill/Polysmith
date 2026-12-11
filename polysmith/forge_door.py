"""RPG_Forge's hand-off door, from Polysmith's side, for a .bat (forge_door_test.bat) or a person at the command line:

    python -m polysmith.forge_door <hand-off folder>        forge.finish on it: first time, each model in in\\ is taken in
                                                            and finished up to the gate; after the looks, each passed one
                                                            is handed into done\\ for the forge's handoff_in

The same operation an assistant calls through the connector (forge.finish); its answer is printed and logged.
"""
from __future__ import annotations

import json
import sys

from . import ops, paths


def main(argv=None) -> int:
    paths.apply_env()
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print(__doc__)
        return 2
    ans = ops.handle({"op": "forge.finish", "input": {"folder": a[0]}, "who": "the forge's hand-off door"}, inline=True)
    if ans.get("status") != "done":
        print(f"forge.finish: {ans.get('status')} - {ans.get('message')}")
        return 1
    r = ans["result"]
    print(f"hand-off {r['handoff']}: {len(r['entries'])} model(s), {r['handed']} handed back")
    for e in r["entries"]:
        print(f"  {e['job']}: {e.get('asset', '-')}: {e.get('state')}")
    print(ans.get("next", ""))
    print(json.dumps(r, indent=1)[:4000], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
