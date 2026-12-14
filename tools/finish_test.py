"""Build F, G3: finish_test.bat. Everything build F made, run on this computer with nobody at the keyboard, then one page.

    finish_test.bat              every step, in order (hours)
    finish_test.bat plan         only lists the steps, what would be skipped and why
    finish_test.bat only=a,b     only those steps (names as plan shows them)
    finish_test.bat page         only makes the page again from the newest run

Order (the plan's G3): the quick tests; on the first subject the head (first template, then the second, both through to
the gate: builds 2b and 2d's head steps in the engine), the skin (8a's steps, then the layers, relief, states, the pack
and the Skin set with the kit), the performance (the sung line and its set), the first subject's hair, Phase 4's test (the hands, the join, the
skin at the join, the body's new surface and build 4b, through the connector), the person delivered and its body gate,
the kit's own test project, the body's surface by Blender's remesh; then the hair chain on the other three subjects
(build 2d's hair steps and build F's). A step that fails or runs past its time does not stop the ones
after it. Nothing here sends a job to a graphics card's ComfyUI (no step needs one); Blender and the engine run as their
own programs.

Build R, R0.1, the run knows its own state: every source file (polysmith, gate, tools, blender, tests, the .bat files) is
hashed at the start and after each step, and the page says which files changed during the run and which steps ran
before the change (their results speak for the old file). The run hands its id down (POLYSMITH_PARENT_RUN): it lists
only the runs it started, by that id, never by time, and the gate runs of the assets those runs touched, inside the
run's own hours. Every stamp is this computer's local time, whichever shell made it (polysmith.log.local_now).
R0.9: the page opens on one contact sheet per lane (tools/review_sheet.py), the whole figure first, each with its
verdict in one line, before any table.

What it writes:
    logs\\runs\\<stamp>_finish_test\\        summary.txt, summary.json, output.log, <step>.log, sources.json
    local\\run\\finish_test_last.html        the page: every still beside its portrait, every number, every fail by
                                            name, and what to look at first (opened at the end)
"""
from __future__ import annotations

import datetime
import html
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import test_all as TA  # noqa: E402  (its runner, its pythons, its checks)
from polysmith import log as plog  # noqa: E402  (local time whichever shell; the run id handed down)

PY, PYM, LOCAL, RUNS = TA.PY, TA.PYM, TA.LOCAL, TA.RUNS
# the subject's own head asset (not a new one): Phase 4's test joins the asset named in local/head_subject.json
HEAD = "landmarks fit delight bake skin eyes mouth shapes lod export join gate".split()
# recipe.hair: split to look in order, the route by rule (strand first for a principal person, ringlets for tight
# curls), Blender's tiles where Blender is, mended before failing; then the Hair set in the engine
HAIR = "new recipe gate".split()
CURLS = HAIR

LOOK_FIRST = {
    "head": "the eyes at rest in the face close-ups (same opening, gazes straight), the ears and the neck against the "
            "cheek's colour, the brows (no torn outline)",
    "skin": "the cheek and forehead close-ups beside the portrait (pores, no plastic), the ear lit from behind",
    "perform": "the film: the mouth on each word, the lips shut on P, B and M, the blinks",
    "body": "the shoulders close (no funnel at the yoke), the chest and forearm close-ups (no facets)",
    "person": "the delivered figure: one skin tone face to hands, nothing showing through",
    "kit": "the kit's stills against the gate's: the same face, and each state (flush ... sun) on its own",
    "hair": "the wavy subject's crown (no bare wedge), the braided subject's hairline, the first subject's parting and "
            "shoulder panels in the wind, the curls' dome between the ringlets",
}


# ------------------------------------------------------------------------------------------------ R0.1, the run's state
SOURCE_DIRS = ("polysmith", "gate", "tools", "blender", "tests")   # code; templates hold fetched data, not source
SOURCE_EXT = {".py", ".gd", ".gdshader", ".json", ".bat", ".cfg", ".godot", ".tres", ".tscn", ".txt"}


def source_hashes() -> dict:
    """Every source file of the tree and its hash (the .bat files at the top, and everything under SOURCE_DIRS but
    caches): what the run is running."""
    import hashlib
    out = {}
    files = [p for p in ROOT.glob("*.bat")]
    for d in SOURCE_DIRS:
        base = ROOT / d
        if base.is_dir():
            files += [p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in SOURCE_EXT
                      and "__pycache__" not in p.parts and "_moved" not in p.parts]
    for p in files:
        try:
            out[p.relative_to(ROOT).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
        except OSError:
            continue
    return out


def changes_between(a: dict, b: dict) -> list[str]:
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def tagged_runs(run_id: str) -> list[dict]:
    """The runs this run started: those whose command.json names it as parent (handed down through the environment)."""
    out = []
    if not RUNS.is_dir():
        return out
    for d in RUNS.iterdir():
        c = d / "command.json"
        if not d.is_dir() or not c.is_file():
            continue
        try:
            j = json.loads(c.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if j.get("parent") == run_id:
            out.append({"id": d.name, "name": j.get("name"), "started": j.get("started"), "argv": j.get("argv")})
    return sorted(out, key=lambda r: r["id"])


def run_step(step: dict, folder: Path, everything, run_id: str) -> dict:
    """test_all's runner with the run's id handed down; the step's runs are those that carry the id, never those that
    merely began while it ran."""
    before = {r["id"] for r in tagged_runs(run_id)}
    old = os.environ.get("POLYSMITH_PARENT_RUN")
    os.environ["POLYSMITH_PARENT_RUN"] = run_id
    try:
        r = TA.run_step(step, folder, everything)
    finally:
        if old is None:
            os.environ.pop("POLYSMITH_PARENT_RUN", None)
        else:
            os.environ["POLYSMITH_PARENT_RUN"] = old
    mine = [x["id"] for x in tagged_runs(run_id) if x["id"] not in before]
    others = [n for n in r.get("runs", []) if n not in mine]
    r["runs"] = mine
    if others:
        r["others_meanwhile"] = others      # begun while the step ran, by someone else: not this run's, said apart
    return r


def subjects() -> list[str]:
    try:
        d = json.loads((LOCAL / "hair_subjects.json").read_text(encoding="utf-8"))
        return [k for k, v in d.items() if not k.startswith("_") and isinstance(v, dict)]
    except Exception:  # noqa: BLE001
        return []


def steps() -> list[dict]:
    no_env = TA._has(PY, "Polysmith's environment is missing: run install.bat")
    no_mcp = no_env or TA._has(PYM, "the connector's environment is missing: run mcp_setup.bat")
    no_subject = TA._has(LOCAL / "head_subject.json", "local\\head_subject.json does not name a test subject")
    no_mp = None if (no_env or no_subject) else TA._mediapipe()
    head_skip = no_env or no_subject or no_mp
    out: list[dict] = []

    def add(name, lane, title, cmd, skip=None, minutes=60):
        out.append({"name": name, "lane": lane, "title": title, "cmd": [str(c) for c in cmd], "skip": skip,
                    "minutes": minutes, "card": False})

    add("doctor", "tests", "the doctor (reads only)", [PY, "-m", "polysmith", "doctor"], no_env, 10)
    tests = sorted((ROOT / "tests").glob("test_phase*.py")) + sorted((ROOT / "tests").glob("test_buildf_*.py")) \
        + sorted((ROOT / "tests").glob("test_look_*.py")) + sorted((ROOT / "tests").glob("test_finish_*.py")) \
        + sorted((ROOT / "tests").glob("test_worker_*.py")) \
        + sorted((ROOT / "tests").glob("test_buildr_*.py")) + sorted((ROOT / "tests").glob("test_buildp_*.py")) \
        + sorted((ROOT / "tests").glob("test_buildq*.py"))
    # build R's own test files (test_buildr_*) were never in this list, so the finish test did not run them: build P
    for t in tests:
        add("quick_" + t.stem.replace("test_", ""), "tests", f"quick tests, {t.name}", [PY, t.relative_to(ROOT)],
            no_env, 30)
    add("figures", "tests", "the gate's fixed figures", [PY, Path("tests") / "test_figures.py"], no_env, 5)
    if not TA.FACE_MODEL.exists():
        add("fetch_face_model", "tests", "fetch the face landmark model",
            [PY, "-m", "polysmith", "fetch", "templates", "--only", "mediapipe_face"], no_env, 15)
    if not TA.HAND_KIT.exists():
        add("fetch_hand_kit", "tests", "fetch the hand template",
            [PY, "-m", "polysmith", "fetch", "templates", "--only", "makehuman_hand"], no_env, 15)
    add("head_ict", "head", "the head, every stage again to the gate (first template; builds 2b, 2d, F block A)",
        [PY, "-m", "polysmith.head.steps", *HEAD], head_skip, 90)
    add("head_mh", "head", "the head on the second template (MakeHuman), every stage to the gate",
        [PY, "-m", "polysmith.head.steps", "mh", *HEAD], head_skip, 90)
    add("skin", "skin", "the skin, a fresh asset from the newest head: 8a's steps to the Skin set",
        [PY, "-m", "polysmith.skin.steps", "new", "all"], head_skip, 45)
    add("skin_layers", "skin", "the skin's layers, relief, states, the pack, and the Skin set drawn by the kit",
        [PY, Path("tools") / "finish_ops.py", "skin_layers"], head_skip, 45)
    add("perform", "perform", "the sung line on the head, and the Performance set (stills and the film)",
        [PY, Path("tools") / "finish_ops.py", "perform"], no_env or no_subject, 45)
    add("hair_first", "hair", "the hair of the first subject, a fresh asset, every stage to the Hair set",
        [PY, "-m", "polysmith.hair.steps", *HAIR], no_env or no_subject, 90)
    add("body", "body", "Phase 4's test: hands, the join, the skin at the join, the body's new surface (build 4b)",
        [PYM, "-m", "polysmith.body.phase4_test"], no_mcp or no_subject, 150)
    add("person", "person", "the person delivered (kit's extras, hair, performance beside it) and its body gate",
        [PY, Path("tools") / "finish_ops.py", "person"], no_env or no_subject, 60)
    add("person_gate", "person", "the Person set in the engine, through the kit (full length, face close beside the "
        "portrait, the head turning with the hair, a walk, the sung line)",
        [PY, Path("tools") / "finish_ops.py", "person_gate"], no_env or no_subject, 60)
    add("kit", "kit", "the kit's own test project on the delivered person and on the packed head (no gate code)",
        [PY, Path("tools") / "finish_ops.py", "kit"], no_env or no_subject, 45)
    add("remesh", "body", "the body's surface by Blender's remesh, then the body gate again",
        [PY, Path("tools") / "finish_ops.py", "remesh"], no_env or no_subject, 60)
    for name in subjects():
        chain = CURLS if name == "curls" else HAIR
        add(f"hair_{name}", "hair", f"the hair of the {name} subject, a fresh asset, every stage to the Hair set",
            [PY, "-m", "polysmith.hair.steps", f"subject={name}", *chain], no_env, 90)
    add("crowd", "person", "six crowd people from the delivered people: tones, heights and builds, crowd-size pictures (H2)",
        [PY, Path("tools") / "finish_ops.py", "crowd"], no_env, 30)
    add("cast", "person", "the cast sheet: every delivered person side by side, one scale, one light (H4)",
        [PY, Path("tools") / "finish_ops.py", "cast"], no_env, 45)
    return out


# ------------------------------------------------------------------------------------------------ the page
def _rel(p: Path) -> str:
    try:
        return os.path.relpath(p, LOCAL / "run").replace("\\", "/")
    except ValueError:
        return p.resolve().as_uri()


def _portrait(aid: str) -> Path | None:
    from polysmith import store
    try:
        r = store.load(aid)
    except Exception:  # noqa: BLE001
        return None
    head = ((r.get("hair") or {}).get("head_asset") or (r.get("person") or {}).get("head_asset")
            or (r.get("skin") or {}).get("head_asset") or (aid[:-5] if aid.endswith("_skin") else None)
            or (aid.split("_skin_")[0] if "_skin_" in aid else None) or aid)
    for h in (head, aid):
        p = store.folder(h) / "in" / "portrait.png" if h else None
        if p is not None and p.is_file():
            return p
    return None


def _assets_in(run_ids: list[str]) -> set:
    """The assets the given runs touched: every asset id named in their command.json or result.json."""
    from polysmith import paths
    work = paths.ROOT / "work"
    ids = {p.name for p in work.iterdir() if p.is_dir()} if work.is_dir() else set()
    seen = set()
    for r in run_ids:
        for f in ("command.json", "result.json"):
            q = RUNS / r / f
            if q.is_file():
                try:
                    txt = q.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                import re
                for w in set(re.findall(r"[A-Za-z0-9_\-]+", txt)):
                    if w in ids:
                        seen.add(w)
    return seen


def _gate_runs(since: str, until: str | None = None, assets: set | None = None) -> list[dict]:
    """Every gate run made since `since` (a stamp; until `until` when given), newest last: asset, set, folder, judged
    numbers and fails. With `assets` (R0.1): only the gate runs of the assets this run's own runs touched."""
    from polysmith import paths, store
    rows = []
    work = paths.ROOT / "work"
    for a in sorted(p.name for p in work.iterdir() if p.is_dir()) if work.is_dir() else []:
        if assets is not None and a not in assets:
            continue
        g = work / a / "gate"
        if not g.is_dir():
            continue
        for run in sorted(p for p in g.iterdir() if p.is_dir()):
            if run.name[:15] < since or (until is not None and run.name[:15] > until):
                continue
            j = {}
            for f in ("judged.json", "result.json"):
                if (run / f).is_file():
                    try:
                        j = json.loads((run / f).read_text(encoding="utf-8"))
                        break
                    except Exception:  # noqa: BLE001
                        pass
            fails = list(j.get("measurement_fails") or j.get("fails") or [])
            rows.append({"asset": a, "run": run.name, "set": run.name[16:], "folder": run, "judged": j,
                         "fails": fails, "state": j.get("state"),
                         "stills": sorted(p for p in run.glob("*.png") if not p.name.startswith("_"))})
    return rows


def _flat(d, prefix="", out=None, depth=0):
    out = {} if out is None else out
    if isinstance(d, dict) and depth < 3:
        for k, v in d.items():
            if k in ("stills", "views", "notes", "set", "input", "materials", "springs", "adapter", "engine"):
                continue
            _flat(v, f"{prefix}{k}.", out, depth + 1)
    elif isinstance(d, (int, float, str, bool)) and len(str(d)) < 80:
        out[prefix[:-1]] = d
    return out


def page(summary: dict, folder: Path, out: Path | None = None) -> Path:
    from polysmith import paths
    since = summary["stamp"]
    run_id = summary.get("run_id")
    until = summary.get("until")
    if run_id:
        mine = [n for s in summary["steps"] for n in s.get("runs", [])]
        gates = _gate_runs(since, until, _assets_in(mine))
    else:                                   # a run from before R0.1: by time, as it was (and said on the page)
        gates = _gate_runs(since, until)
    ops_files = {p.stem[len("finish_ops_"):]: json.loads(p.read_text(encoding="utf-8"))
                 for p in (LOCAL / "run").glob("finish_ops_*.json")} if (LOCAL / "run").is_dir() else {}
    e = html.escape
    st = summary["steps"]
    bad = [s for s in st if s["result"] not in ("passed", "skipped")]
    gate_fails = [g for g in gates if g["fails"]]
    css = ("body{font:14px system-ui,sans-serif;margin:24px;background:#16181c;color:#e6e6e6}"
           "h1{font-size:22px}h2{font-size:18px;margin-top:32px;border-bottom:1px solid #444}"
           "table{border-collapse:collapse}td,th{padding:3px 10px;border-bottom:1px solid #333;text-align:left;"
           "vertical-align:top}.passed{color:#7bd88f}.FAILED,.fail{color:#ff6b6b}.TIMED{color:#ffb86b}"
           ".skipped{color:#999}.stills{display:flex;flex-wrap:wrap;gap:8px}.stills figure{margin:0;width:300px}"
           ".stills img{width:300px;border:1px solid #333}.stills figcaption{font-size:12px;color:#aaa}"
           ".portrait img{border:2px solid #6aa0ff}details{margin:6px 0}code{color:#9cdcfe}")
    h = [f"<!doctype html><meta charset=utf-8><title>Polysmith finish test {e(since)}</title><style>{css}</style>",
         f"<h1>Polysmith, build F's finish test: {e(since)}, {summary.get('minutes', '?')} minutes</h1>",
         f"<p>Steps: passed {summary['counts'].get('passed', 0)}, failed {summary['counts'].get('FAILED', 0)}, "
         f"timed out {summary['counts'].get('TIMED OUT', 0)}, skipped {summary['counts'].get('skipped', 0)}. "
         f"Gate runs: {len(gates)}, with fails: {len(gate_fails)}. The run's folder: <code>{e(str(folder))}</code></p>"]
    # R0.1: what the run was running, and whether it held still
    ch = summary.get("source_changes") or []
    if not run_id:
        h.append("<p class=fail>This run is from before the finish test knew its own state: its runs are listed by "
                 "time, and may include other sessions' runs.</p>")
    elif ch:
        h.append(f"<h2 class=fail>The tree changed while this run ran: {len(ch)} file(s)</h2><p>Every step listed "
                 "before a change ran on the old file; its result speaks for the old file, not this one.</p><table>"
                 "<tr><th>file</th><th>first seen changed after</th><th>steps that ran before the change</th></tr>")
        for c in ch:
            h.append(f"<tr><td><code>{e(c['file'])}</code></td><td>{e(c['after'])}</td>"
                     f"<td>{e(', '.join(c['steps_before']) or 'none')}</td></tr>")
        h.append("</table>")
    else:
        h.append(f"<p class=passed>The tree held still: none of its {summary.get('source_files', '?')} source files "
                 "changed while this run ran.</p>")
    # R0.9: one contact sheet per lane, the whole figure first, each with its verdict in one line
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import review_sheet as RS
        for g in gates:
            g["portrait"] = _portrait(g["asset"])
        kit_dir = LOCAL / "run" / "finish_kit"
        kit_stills = sorted(kit_dir.glob("*/kit_*.png")) if kit_dir.is_dir() else []
        shs = RS.sheets(gates, paths.ensure(LOCAL / "run" / "review_sheets" / str(run_id or since)), kit_stills)
        h.append("<h2>One glance: a sheet per lane</h2><p>The portrait beside the same view, then the close-ups, the "
                 "failing views first and framed red.</p>")
        for s in shs:
            cls = "fail" if s["failing"] or "fail(s)" in s["verdict"] else "passed"
            h.append(f"<p class={cls}><b>{e(s['verdict'][:400])}</b></p>")
            for one in (s.get("by_asset") or [s]):        # P0.7: several assets in a lane, a sheet for each, named
                if one.get("file"):
                    h.append(f"<p>{e(', '.join(one.get('shows') or []))}<br><a href='{_rel(Path(one['file']))}'>"
                             f"<img loading=lazy style='max-width:100%' src='{_rel(Path(one['file']))}'></a></p>")
    except Exception as ex:  # noqa: BLE001 - the page stands without its sheets, and says so
        h.append(f"<p class=fail>The contact sheets could not be made: {e(type(ex).__name__)}: {e(str(ex))}</p>")
    h.append("<h2>Look at first</h2><ol>")
    for s in bad:
        h.append(f"<li class=fail>{e(s['name'])}: {e(s['result'])} {e(s.get('detail', ''))} "
                 f"(its log: <code>{e(s['name'])}.log</code> in the run's folder)</li>")
    for g in gate_fails:
        h.append(f"<li class=fail>{e(g['asset'])} {e(g['set'])} ({e(g['run'])}): " +
                 "; ".join(e(str(x)) for x in g["fails"][:6]) + "</li>")
    for lane in ("head", "skin", "perform", "body", "person", "kit", "hair"):
        if any(s["lane"] == lane and s["result"] != "skipped" for s in st):
            h.append(f"<li>{e(lane)}: {e(LOOK_FIRST[lane])}</li>")
    h.append("</ol>")
    h.append("<h2>Every step</h2><table><tr><th>step</th><th>result</th><th>minutes</th><th>what</th><th>its runs</th></tr>")
    for s in st:
        cls = s["result"].split()[0]
        h.append(f"<tr><td>{e(s['name'])}</td><td class='{e(cls)}'>{e(s['result'])} {e(s.get('detail', ''))}</td>"
                 f"<td>{s.get('minutes', 0)}</td><td>{e(s['title'])}</td><td>{'<br>'.join(e(r) for r in s.get('runs', []))}"
                 + (f"<details><summary>{len(s['others_meanwhile'])} run(s) by others meanwhile (not this run's)"
                    f"</summary>{'<br>'.join(e(r) for r in s['others_meanwhile'])}</details>" if s.get("others_meanwhile") else "")
                 + "</td></tr>")
    h.append("</table>")
    if ops_files:
        h.append("<h2>The operations finish_ops ran</h2>")
        for k, v in sorted(ops_files.items()):
            h.append(f"<details open><summary>{e(k)}: {'ok' if v.get('ok') else 'NOT OK'} ({e(v.get('at', ''))})</summary><table>")
            for c in v.get("calls", []):
                r = c.get("result") or {}
                said = r.get("measurement_fails") or r.get("fails") or r.get("said") or c.get("message") or ""
                h.append(f"<tr><td>{e(str(c.get('op')))}</td><td class={'passed' if c.get('status') == 'done' else 'fail'}>"
                         f"{e(str(c.get('status')))}</td><td>{e(str(r.get('stage') or r.get('run') or c.get('on') or ''))}"
                         f"</td><td>{e(json.dumps(said, default=str)[:600])}</td></tr>")
                if c.get("op") == "person.cast" and r.get("folder"):
                    fold = ROOT / str(r["folder"])
                    h.append("<tr><td colspan=4><div class=stills>" + "".join(
                        f"<figure><img loading=lazy src='{_rel(fold / (str(n) + '.png'))}'><figcaption>{e(str(n))}"
                        f"</figcaption></figure>" for n in (r.get("stills") or [])) + "</div></td></tr>")
                if c.get("op") == "kit_test":
                    shots = (r.get("stills") or [])
                    h.append("<tr><td colspan=4><div class=stills>" + "".join(
                        f"<figure><img loading=lazy src='{_rel(Path(x['file']))}'><figcaption>{e(x['name'])}</figcaption></figure>"
                        for x in shots) + "</div></td></tr>")
            h.append("</table></details>")
    h.append("<h2>Every gate run, its stills beside the portrait, every number</h2>")
    for g in gates:
        por = _portrait(g["asset"])
        cls = "fail" if g["fails"] else "passed"
        h.append(f"<details {'open' if g['fails'] or g['set'] in ('head', 'skin', 'hair', 'person') else ''}>"
                 f"<summary class={cls}>{e(g['asset'])}: {e(g['set'])} set, {e(g['run'])}, "
                 f"{'FAILS: ' + str(len(g['fails'])) if g['fails'] else 'measurements pass'}</summary>")
        if g["fails"]:
            h.append("<ul>" + "".join(f"<li class=fail>{e(str(x))}</li>" for x in g["fails"]) + "</ul>")
        h.append("<div class=stills>")
        if por is not None:
            h.append(f"<figure class=portrait><img loading=lazy src='{_rel(por)}'><figcaption>the portrait</figcaption></figure>")
        for p in g["stills"]:
            h.append(f"<figure><img loading=lazy src='{_rel(p)}'><figcaption>{e(p.stem)}</figcaption></figure>")
        h.append("</div>")
        nums = _flat(g["judged"])
        if nums:
            h.append("<details><summary>every number</summary><table>" + "".join(
                f"<tr><td>{e(k)}</td><td>{e(str(v))}</td></tr>" for k, v in sorted(nums.items())) + "</table></details>")
        h.append("</details>")
    if not gates:
        h.append("<p>No gate ran in this run.</p>")
    h.append("<p>A pass is a pass of the measurements; the looks are yours. Send the run's summary.txt and this page's "
             "folder name.</p>")
    out = out or paths.ensure(LOCAL / "run") / "finish_test_last.html"
    out.write_text("\n".join(h), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    words = [a.lower() for a in argv]
    todo = steps()
    only = next((a.split("=", 1)[1].split(",") for a in argv if a.lower().startswith("only=")), None)
    if only:
        unknown = [o for o in only if o not in {s["name"] for s in todo}]
        if unknown:
            print(f"No step named {', '.join(unknown)}. The steps are: {', '.join(s['name'] for s in todo)}")
            return 2
        todo = [s for s in todo if s["name"] in only]
    if "plan" in words:
        print(f"{len(todo)} steps:")
        for s in todo:
            print(f"  {s['name']:<22} {'SKIP: ' + s['skip'] if s['skip'] else s['title']}")
            if not s["skip"]:
                print(f"  {'':<22} {' '.join(s['cmd'])}  (at most {s['minutes']} min)")
        return 0
    if "page" in words:
        last = sorted(RUNS.glob("*_finish_test"), key=lambda q: q.stat().st_mtime)    # by when, not by name
        if not last:
            print("No finish test has run yet.")
            return 1
        summary = json.loads((last[-1] / "summary.json").read_text(encoding="utf-8"))
        p = page(summary, last[-1])
        print(f"The page: {p}")
        return 0

    stamp = plog.local_now().strftime("%Y%m%d-%H%M%S")
    folder = RUNS / f"{stamp}_finish_test"
    folder.mkdir(parents=True, exist_ok=True)
    run_id = folder.name                    # handed down to every step: its runs carry it as their parent
    results: list[dict] = []
    t0 = time.time()
    count = {}
    start_src = source_hashes()
    last_src = start_src
    changes: dict = {}
    (folder / "sources.json").write_text(json.dumps({"at_start": start_src}, indent=0), encoding="utf-8")

    def look_at_tree(after_step: str) -> None:
        nonlocal last_src
        now = source_hashes()
        for f in changes_between(last_src, now):
            if f not in changes:
                changes[f] = {"file": f, "after": after_step,
                              "steps_before": [r["name"] for r in results if r["result"] != "skipped"]}
        last_src = now

    with open(folder / "output.log", "w", encoding="utf-8") as everything:
        head = TA.Tee(everything)
        head.say(f"Polysmith, build F's finish test. {len(todo)} steps; it asks nothing and goes on past a failure.")
        head.say(f"This run: {folder}")
        for s in todo:
            if s["skip"]:
                head.say(f"\n== {s['name']}: skipped: {s['skip']}")
                results.append({"name": s["name"], "lane": s["lane"], "title": s["title"], "result": "skipped",
                                "detail": s["skip"], "minutes": 0.0, "runs": []})
            else:
                r = run_step(s, folder, everything, run_id)
                results.append({"name": s["name"], "lane": s["lane"], "title": s["title"], "cmd": s["cmd"], **r})
                look_at_tree(s["name"])
                if changes:
                    head.say(f"== the tree has changed during this run: {', '.join(sorted(changes))[:600]}")
            (folder / "summary.json").write_text(json.dumps({"finished": False, "stamp": stamp, "run_id": run_id,
                                                             "steps": results, "source_changes": list(changes.values())},
                                                            indent=1), encoding="utf-8")
        total = round((time.time() - t0) / 60, 1)
        count = {k: sum(1 for r in results if r["result"] == k) for k in ("passed", "FAILED", "TIMED OUT", "skipped")}
        look_at_tree("the last step")
        summary = {"finished": True, "stamp": stamp, "until": plog.local_now().strftime("%Y%m%d-%H%M%S"),
                   "run_id": run_id, "minutes": total, "counts": count, "steps": results,
                   "source_files": len(start_src), "source_changes": list(changes.values())}
        (folder / "sources.json").write_text(json.dumps({"at_start": start_src, "at_end": last_src,
                                                         "changes": list(changes.values())}, indent=0), encoding="utf-8")
        (folder / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        lines = [f"Polysmith finish test, {stamp}, {total} minutes.",
                 f"passed {count['passed']}   FAILED {count['FAILED']}   TIMED OUT {count['TIMED OUT']}   "
                 f"skipped {count['skipped']}", ""]
        if changes:
            lines += [f"THE TREE CHANGED DURING THIS RUN: {len(changes)} file(s); the steps before each change ran on the "
                      "old file:"] + [f"  {c['file']}  (after {c['after']})" for c in changes.values()] + [""]
        for r in results:
            lines.append(f"{r['result']:<10} {r['name']:<22} {r['minutes']:>6} min   {r['detail']}")
            for n in r["runs"]:
                lines.append(f"{'':<10} {'':<22} its run: logs\\runs\\{n}")
        try:
            p = page(summary, folder)
            lines += ["", f"The page: {p}"]
        except Exception as e:  # noqa: BLE001 - the summary stands without the page
            import traceback
            head.say(traceback.format_exc())
            lines += ["", f"The page could not be made: {type(e).__name__}: {e} (finish_test.bat page tries again)"]
        lines += [f"This run: {folder}"]
        (folder / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        head.say("")
        head.say("#" * 100)
        for line in lines:
            head.say(line)
    return 0 if not (count.get("FAILED") or count.get("TIMED OUT")) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
