"""Build R, R0.1 and R0.9: the finish test knows its own state and its page leads with one glance. Quick: no step of
the finish test is run; its pieces are, on a made tree, made runs and made stills."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import finish_test as FT  # noqa: E402
import review_sheet as RS  # noqa: E402


def test_the_tree_is_hashed_and_a_change_is_found():
    a = FT.source_hashes()
    assert any(k.startswith("polysmith/") for k in a) and any(k.endswith(".bat") for k in a)
    b = dict(a)
    some = sorted(a)[0]
    b[some] = "changed"
    b["polysmith/new_file.py"] = "x"
    assert FT.changes_between(a, b) == sorted([some, "polysmith/new_file.py"])


def test_runs_are_listed_by_the_id_handed_down_not_by_time(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    for name, parent in (("20261212-100000_a_1", "FT1"), ("20261212-100001_b_2", ""), ("20261212-100002_c_3", "FT1")):
        (runs / name).mkdir(parents=True)
        (runs / name / "command.json").write_text(json.dumps({"name": name, "parent": parent}), encoding="utf-8")
    monkeypatch.setattr(FT, "RUNS", runs)
    got = [r["id"] for r in FT.tagged_runs("FT1")]
    assert got == ["20261212-100000_a_1", "20261212-100002_c_3"]          # the other session's run is not listed


def test_the_page_says_the_tree_changed_and_which_steps_ran_before(tmp_path, monkeypatch):
    monkeypatch.setattr(FT, "_gate_runs", lambda *a, **k: [])
    monkeypatch.setattr(FT, "LOCAL", tmp_path)                 # no kit stills, no sheets of this computer's runs
    summary = {"stamp": "20261212-100000", "until": "20261212-110000", "run_id": "20261212-100000_finish_test",
               "minutes": 60, "counts": {"passed": 2}, "source_files": 500,
               "steps": [{"name": "head_ict", "lane": "head", "title": "the head", "result": "passed", "minutes": 1,
                          "runs": []},
                         {"name": "skin", "lane": "skin", "title": "the skin", "result": "passed", "minutes": 1,
                          "runs": [], "others_meanwhile": ["20261212-100500_hair_bones_12"]}],
               "source_changes": [{"file": "polysmith/head/fit.py", "after": "head_ict", "steps_before": ["head_ict"]}]}
    out = FT.page(summary, tmp_path, out=tmp_path / "page.html")
    txt = out.read_text(encoding="utf-8")
    assert "The tree changed while this run ran" in txt and "polysmith/head/fit.py" in txt
    assert "by others meanwhile (not this run's)" in txt
    quiet = dict(summary, source_changes=[])
    assert "The tree held still" in FT.page(quiet, tmp_path, out=tmp_path / "quiet.html").read_text(encoding="utf-8")


def test_local_time_whichever_shell():
    from polysmith import log
    now = log.local_now()
    assert abs((now - __import__("datetime").datetime.now()).total_seconds()) < 24 * 3600


def test_a_sheet_per_lane_failing_views_first(tmp_path):
    run = tmp_path / "work" / "someone" / "gate" / "20261212-100000_skin"
    run.mkdir(parents=True)
    good = np.full((90, 160, 3), (87, 90, 96), np.uint8)
    good[20:80, 50:110] = (190, 140, 120)
    bad = good.copy()
    bad[20:80, 50:110] = 0
    Image.fromarray(good).save(run / "front.png")
    Image.fromarray(bad).save(run / "cheek_close.png")
    rows = [{"asset": "someone", "run": run.name, "set": "skin", "folder": run, "fails": [],
             "stills": [run / "front.png", run / "cheek_close.png"]}]
    s = RS.sheets(rows, tmp_path / "sheets")
    assert s[0]["lane"] == "skin" and Path(s[0]["file"]).is_file()
    assert s[0]["failing"] == ["someone cheek_close"] and "black still" in s[0]["verdict"]


if __name__ == "__main__":
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    _s.exit(run(globals()))
