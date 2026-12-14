"""Every test this computer can run, one after another, with nobody at the keyboard.

    test_all.bat                 every test that sends nothing to a graphics card
    test_all.bat card            the same, and the two that send jobs to a ComfyUI (six picture edits for the hair's
                                 flow, two rigging jobs); each job still waits for the card lock and a free queue
    test_all.bat plan            only lists what would run and what would be skipped, and why
    test_all.bat only=head_ict,hair          only those steps (names as 'plan' shows them)

It calls the same programs the single .bat files call (head_steps, hair_steps, phase2_test, phase4_test, things_test,
the quick tests, the doctor), in the order they depend on each other. It never asks a question: a step that would need
an answer (something not installed, a file not named in local\\) is skipped and the reason is written down. A step that
fails or runs past its time does not stop the ones after it.

What it writes: logs\\runs\\<stamp>_test_all\\
    summary.txt     one line a step: passed, FAILED, TIMED OUT or skipped, how long, and the step's own run folder
    summary.json    the same for a program to read
    output.log      everything every step printed
    <step>.log      one step's output alone

The looks are not numbers. A step that passes has passed its measurements; its stills (in the step's own run folder)
still wait for someone to look at them.
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "local"
RUNS = ROOT / "logs" / "runs"
WIN = os.name == "nt"


def _python(venv: str, override: str) -> Path:
    if os.environ.get(override):
        return Path(os.environ[override])
    return LOCAL / venv / ("Scripts/python.exe" if WIN else "bin/python")


PY = _python("venv", "POLYSMITH_TEST_PY")            # Polysmith's own environment
PYM = _python("venv_mcp", "POLYSMITH_TEST_PYM")      # the connector's environment

HEAD_STEPS = "landmarks fit delight bake skin eyes mouth shapes lod export join gate".split()
HAIR_STEPS = "split shell flow field strands curves cards bones numbers gate fallback route".split()
HAIR_AFTER_PICTURES = "flowedit field strands curves cards bones numbers gate".split()

FACE_MODEL = ROOT / "templates" / "mediapipe_face" / "files" / "face_landmarker.task"
HAND_KIT = ROOT / "templates" / "makehuman_hand" / "files" / "mpfb2" / "rigs" / "standard" / "weights.default.json"
DEM_BONES = [LOCAL / "native" / "psdb.dll", LOCAL / "native" / "libpsdb.so"]


def _has(path: Path, why: str):
    return None if path.exists() else why


def _mediapipe():
    if not PY.exists():
        return None
    try:
        r = subprocess.run([str(PY), "-c", "import mediapipe"], cwd=ROOT, capture_output=True, timeout=120)
    except Exception as e:  # noqa: BLE001
        return f"could not ask Polysmith's Python for mediapipe ({type(e).__name__})"
    return None if r.returncode == 0 else "mediapipe is not installed: run head_steps.bat once and answer Y"


def _other_hair_subjects() -> list[str]:
    p = LOCAL / "hair_subjects.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    return [k for k, v in d.items() if not k.startswith("_") and isinstance(v, dict)]


def steps(card: bool) -> list[dict]:
    """Every step in order. 'skip' is a reason (a string) when the step cannot run as things stand."""
    no_env = _has(PY, "Polysmith's environment is missing: run install.bat")
    no_mcp = no_env or _has(PYM, "the connector's environment is missing: run mcp_setup.bat")
    no_subject = _has(LOCAL / "head_subject.json", "local\\head_subject.json does not name a test subject")
    no_mp = None if (no_env or no_subject) else _mediapipe()
    head_skip = no_env or no_subject or no_mp
    out: list[dict] = []

    def add(name, title, cmd, skip=None, minutes=60, uses_card=False):
        out.append({"name": name, "title": title, "cmd": [str(c) for c in cmd], "skip": skip, "minutes": minutes,
                    "card": uses_card})

    add("doctor", "the doctor (reads only)", [PY, "-m", "polysmith", "doctor"], no_env, 10)
    for t in sorted((ROOT / "tests").glob("test_phase*.py")) + sorted((ROOT / "tests").glob("test_buildf_*.py")) \
            + sorted((ROOT / "tests").glob("test_look_*.py")) + sorted((ROOT / "tests").glob("test_finish_*.py")) \
            + sorted((ROOT / "tests").glob("test_worker_*.py")) + sorted((ROOT / "tests").glob("test_buildr_*.py")) \
            + sorted((ROOT / "tests").glob("test_buildp_*.py")) \
            + sorted((ROOT / "tests").glob("test_buildq*.py")):          # builds R and P (as finish_test lists them)
        add("quick_" + t.stem.replace("test_", ""), f"quick tests, {t.name}", [PY, t.relative_to(ROOT)], no_env, 30)
    # build G3: two fixed figures the gate's proportions must judge the same way every time (one good, one wrong)
    add("figures", "the gate's fixed figures: a known-good body passes, a long neck fails",
        [PY, Path("tests") / "test_figures.py"], no_env, 5)

    if not FACE_MODEL.exists():
        add("fetch_face_model", "fetch the face landmark model (about 4 MB)",
            [PY, "-m", "polysmith", "fetch", "templates", "--only", "mediapipe_face"], no_env, 15)
    if not HAND_KIT.exists():
        add("fetch_hand_kit", "fetch the hand template",
            [PY, "-m", "polysmith", "fetch", "templates", "--only", "makehuman_hand"], no_env, 15)

    add("head_ict", "the head, every stage to the gate (first template)",
        [PY, "-m", "polysmith.head.steps", *HEAD_STEPS], head_skip, 60)
    add("head_mh", "the head, every stage to the gate (second template)",
        [PY, "-m", "polysmith.head.steps", "mh", *HEAD_STEPS], head_skip, 60)
    add("skin", "skin, build 8a: a fresh skin asset from the newest head, every step to the gate",
        [PY, "-m", "polysmith.skin.steps", "new", "all"], head_skip, 30)
    add("phase2_test", "Phase 2's test: a fresh head through the connector alone",
        [PYM, "-m", "polysmith.connector.phase2_test"], no_mcp or no_subject or no_mp, 60)

    add("hair", "the hair, every stage to the gate",
        [PY, "-m", "polysmith.hair.steps", *HAIR_STEPS], no_env or no_subject, 90)
    for name in _other_hair_subjects():
        add(f"hair_{name}", f"the hair of the subject '{name}': curves and the gate",
            [PY, "-m", "polysmith.hair.steps", f"subject={name}", "curves", "gate"], no_env, 60)
    if card:
        add("hair_pictures", "the hair's flow with the picture model too (six jobs on the card), then on to the gate",
            [PY, "-m", "polysmith.hair.steps", *HAIR_AFTER_PICTURES], no_env or no_subject, 120, True)

    body_args, body_title = [], "Phase 4's test: hands, weights, the whole person"
    if (LOCAL / "cloth_subject.json").exists() and any(p.exists() for p in DEM_BONES):
        body_args.append("cloth")
        body_title += ", and baked cloth"
    if card:
        body_args.append("rig")
        body_title += ", and the rigger comparison (two jobs on the card)"
    add("body", body_title, [PYM, "-m", "polysmith.body.phase4_test", *body_args], no_mcp or no_subject, 120, card)
    if "cloth" not in body_args:
        add("body_cloth", "baked cloth", [], "needs build_dembones.bat run once and local\\cloth_subject.json", 0)

    add("things", "Phase 5's test: a chair, a vehicle, a building piece, and the hero finish",
        [PYM, "-m", "polysmith.connector.things_test"],
        no_mcp or _has(LOCAL / "test_things.json", "local\\test_things.json does not name the three models"), 120)
    return out


class Tee:
    def __init__(self, *files):
        self.files = files
        self.lock = threading.Lock()

    def say(self, text: str = ""):
        with self.lock:
            try:
                print(text, flush=True)
            except Exception:  # noqa: BLE001  (a console that cannot show a character must not stop a test)
                print(text.encode("ascii", "replace").decode("ascii"), flush=True)
            for f in self.files:
                f.write(text + "\n")
                f.flush()


def _kill(proc: subprocess.Popen):
    try:
        if WIN:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=60)
        else:
            proc.kill()
    except Exception:  # noqa: BLE001
        pass


def run_step(step: dict, folder: Path, everything) -> dict:
    before = {p.name for p in RUNS.iterdir()} if RUNS.is_dir() else set()
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    t0 = time.time()
    with open(folder / f"{step['name']}.log", "w", encoding="utf-8") as own:
        tee = Tee(own, everything)
        tee.say("")
        tee.say("=" * 100)
        tee.say(f"== {step['name']}: {step['title']}")
        tee.say(f"== {' '.join(step['cmd'])}")
        tee.say(f"== started {datetime.datetime.now():%H:%M:%S}, at most {step['minutes']} minutes")
        tee.say("=" * 100)
        try:
            proc = subprocess.Popen(step["cmd"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
        except Exception as e:  # noqa: BLE001
            tee.say(f"could not start: {type(e).__name__}: {e}")
            return {"result": "FAILED", "detail": f"could not start: {e}", "minutes": 0.0, "runs": []}

        def pump():
            for line in proc.stdout:
                tee.say(line.rstrip("\r\n"))

        th = threading.Thread(target=pump, daemon=True)
        th.start()
        timed_out = False
        try:
            code = proc.wait(timeout=step["minutes"] * 60)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill(proc)
            try:
                code = proc.wait(timeout=60)
            except Exception:  # noqa: BLE001
                code = None
        th.join(timeout=30)
        minutes = round((time.time() - t0) / 60, 1)
        after = {p.name for p in RUNS.iterdir()} if RUNS.is_dir() else set()
        runs = sorted(n for n in after - before if n != folder.name)
        if timed_out:
            res = {"result": "TIMED OUT", "detail": f"stopped after {step['minutes']} minutes"}
        elif code == 0:
            res = {"result": "passed", "detail": ""}
        else:
            res = {"result": "FAILED", "detail": f"exit code {code}"}
        tee.say(f"== {step['name']}: {res['result']} {res['detail']} ({minutes} min)")
        return {**res, "minutes": minutes, "runs": runs}


def main(argv: list[str]) -> int:
    words = [a.lower() for a in argv]
    card = "card" in words
    only = next((a.split("=", 1)[1].split(",") for a in argv if a.lower().startswith("only=")), None)
    todo = steps(card)
    if only:
        unknown = [o for o in only if o not in {s["name"] for s in todo}]
        if unknown:
            print(f"No step named {', '.join(unknown)}. The steps are: {', '.join(s['name'] for s in todo)}")
            return 2
        todo = [s for s in todo if s["name"] in only]

    if "plan" in words or "--plan" in words:
        print(f"{len(todo)} steps{' (with the card jobs)' if card else ''}:")
        for s in todo:
            print(f"  {s['name']:<22} {'SKIP: ' + s['skip'] if s['skip'] else s['title']}")
            if not s["skip"]:
                print(f"  {'':<22} {' '.join(s['cmd'])}")
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = RUNS / f"{stamp}_test_all"
    folder.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    t0 = time.time()
    with open(folder / "output.log", "w", encoding="utf-8") as everything:
        head = Tee(everything)
        head.say(f"Polysmith, every test in one run. {len(todo)} steps. Card jobs: {'yes' if card else 'no'}.")
        head.say(f"This run: {folder}")
        for s in todo:
            if s["skip"]:
                head.say("")
                head.say(f"== {s['name']}: skipped: {s['skip']}")
                results.append({"name": s["name"], "title": s["title"], "result": "skipped", "detail": s["skip"],
                                "minutes": 0.0, "runs": []})
                continue
            r = run_step(s, folder, everything)
            results.append({"name": s["name"], "title": s["title"], "cmd": s["cmd"], **r})
            (folder / "summary.json").write_text(json.dumps({"finished": False, "steps": results}, indent=1),
                                                 encoding="utf-8")

        total = round((time.time() - t0) / 60, 1)
        count = {k: sum(1 for r in results if r["result"] == k) for k in ("passed", "FAILED", "TIMED OUT", "skipped")}
        lines = [f"Polysmith test_all, {stamp}, {total} minutes. Card jobs: {'yes' if card else 'no'}.",
                 f"passed {count['passed']}   FAILED {count['FAILED']}   TIMED OUT {count['TIMED OUT']}   "
                 f"skipped {count['skipped']}", ""]
        for r in results:
            lines.append(f"{r['result']:<10} {r['name']:<22} {r['minutes']:>6} min   {r['detail']}")
            for n in r["runs"]:
                lines.append(f"{'':<10} {'':<22} its run: logs\\runs\\{n}")
        lines += ["", "A pass is a pass of the measurements. The stills in each step's own run folder still wait for",
                  "a look. Send this folder's summary.txt, and output.log for any step that did not pass.",
                  f"This run: {folder}"]
        (folder / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (folder / "summary.json").write_text(json.dumps({"finished": True, "minutes": total, "card": card,
                                                         "counts": count, "steps": results}, indent=1),
                                             encoding="utf-8")
        head.say("")
        head.say("#" * 100)
        for line in lines:
            head.say(line)
    return 0 if not (count["FAILED"] or count["TIMED OUT"]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
