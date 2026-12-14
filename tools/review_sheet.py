"""Build R, R0.9: one contact sheet per lane, so the finish test's page leads with one glance.

    python tools/review_sheet.py <gate run folder> [<gate run folder> ...] [--out <folder>]

For each lane (the whole figure first, then the head, skin, hands, body, hair, performance and the kit's own stills) one
picture: the portrait beside the same view, then the close-ups, the failing views first, each framed red when it fails
(R0.2's picture measure, or a fail of the run that names it), with its name under it; and one line of verdict. The page
(tools/finish_test.py) opens on these sheets before any table. Used as a module: `sheets(rows, out_dir)`.

Build P, P0.7: a sheet says what it shows. Every sheet carries a banner naming the asset and the run it drew, read from
the run's own folder (work/<asset>/gate/<run>), never from the order it was asked for; a row that names another asset
than its folder is drawn under the folder's name and the difference is said. A lane with several assets (four
subjects' hair) gets one sheet for each asset as well, named `<lane>__<asset>.jpg`, so no sheet can carry another's name.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

LANE_ORDER = ["person", "head", "skin", "hands", "body", "hair", "perform", "kit", "thing"]
LANE_OF_SET = {"person": "person", "head": "head", "skin": "skin", "hands": "hands", "body": "body", "hair": "hair",
               "perform": "perform", "thing": "thing", "kit": "kit"}
FRONT = ("full_length_front", "front", "face_front", "kit_front", "look_front", "mark_viseme_aa", "a_pose_front",
         "spread_left_palm", "turn_000")
TILE = (480, 270)
COLS = 4
MAX_TILES = 16


def _judged(run: Path) -> dict:
    for f in ("judged.json", "result.json"):
        if (run / f).is_file():
            try:
                return json.loads((run / f).read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
    return {}


def still_fails(run: Path, stills: list[Path], fails: list[str]) -> dict:
    """Which stills fail, and why: R0.2 on each (picture.json when the run judged itself, else measured now) and any
    of the run's fails that names a still."""
    from polysmith.look import picture
    out: dict = {}
    pj = run / "picture.json"
    rows = {}
    if pj.is_file():
        try:
            rows = {r["name"]: r for r in json.loads(pj.read_text(encoding="utf-8")).get("rows", [])}
        except Exception:  # noqa: BLE001
            rows = {}
    for s in stills:
        why = []
        r = rows.get(s.stem)
        if r is None:
            try:
                c = picture.check(s, s.stem)
                why += c["fails"]
            except Exception as e:  # noqa: BLE001
                why.append(f"not read: {e}")
        else:
            if (r.get("black_share") or 0) > picture.LIMITS["black_share"] and not any(k in s.stem for k in picture.BACKLIT):
                why.append(f"{s.stem}: black still ({r['black_share']:.0%})")
            if (r.get("clipped_share") or 0) > picture.LIMITS["clipped_share"]:
                why.append(f"{s.stem}: clipped white ({r['clipped_share']:.1%})")
        why += [f for f in fails if s.stem in str(f)]
        if why:
            out[s.stem] = why
    return out


def _tile(img_path: Path | None, label: str, bad: bool, portrait: bool = False):
    from PIL import Image, ImageDraw, ImageOps
    t = Image.new("RGB", TILE, (24, 26, 30))
    if img_path is not None and img_path.is_file():
        try:
            im = Image.open(img_path).convert("RGB")
            im = ImageOps.contain(im, (TILE[0], TILE[1] - 18))
            t.paste(im, ((TILE[0] - im.size[0]) // 2, 0))
        except Exception:  # noqa: BLE001
            pass
    d = ImageDraw.Draw(t)
    colour = (255, 80, 80) if bad else ((110, 160, 255) if portrait else (150, 150, 150))
    d.rectangle([0, 0, TILE[0] - 1, TILE[1] - 1], outline=colour, width=4 if bad or portrait else 1)
    d.text((6, TILE[1] - 16), label[:70], fill=colour)
    return t


BANNER = 26


def asset_of(g: dict) -> tuple[str, str]:
    """(the asset a run's folder belongs to, what to say when the row named another). A gate run lives in
    work/<asset>/gate/<run>: the folder is the witness, not the row's own word."""
    said = str(g.get("asset") or "")
    run = Path(g["folder"])
    if run.parent.name == "gate" and run.parent.parent.name and run.parent.parent.name != said:
        real = run.parent.parent.name
        return real, (f"asked for as {said!r}, drawn from {real!r}'s own folder" if said else "")
    return said, ""


def _banner(sh, text: str):
    from PIL import Image, ImageDraw
    out = Image.new("RGB", (sh.size[0], sh.size[1] + BANNER), (36, 40, 48))
    out.paste(sh, (0, BANNER))
    ImageDraw.Draw(out).text((8, 7), text[:200], fill=(230, 230, 230))
    return out


def sheet(lane: str, runs: list[dict], out_dir: Path, name: str = "") -> dict:
    """One lane's sheet from its gate runs (each {"asset", "run", "folder", "fails", "stills", "portrait"}), the
    newest run of each asset; returns {"lane", "file", "verdict", "failing", "runs"}."""
    from PIL import Image
    tiles, failing, verdict_bits, shown, notes = [], [], [], [], []
    several = len({asset_of(g)[0] for g in runs}) > 1
    for g in runs:
        g = dict(g)
        g["asset"], note = asset_of(g)
        if note:
            notes.append(note)
        shown.append(f"{g['asset']} ({g.get('run', Path(g['folder']).name)})")
        tag = f"{g['asset']}: " if several else ""
        run = Path(g["folder"])
        stills = [Path(s) for s in g.get("stills") or sorted(run.glob("*.png"))]
        stills = [s for s in stills if not s.name.startswith("_") and "beside_portrait" not in s.name]
        fails = [str(f) for f in g.get("fails") or []]
        bad = still_fails(run, stills, fails)
        failing += [f"{g['asset']} {k}" for k in bad]
        front = next((s for n in FRONT for s in stills if s.stem == n), stills[0] if stills else None)
        por = g.get("portrait")
        if por:
            tiles.append(_tile(Path(por), f"{g['asset']}: the portrait", False, portrait=True))
        if front is not None:
            tiles.append(_tile(front, f"{tag}{front.stem}" + ("  FAILS" if front.stem in bad else ""), front.stem in bad))
        rest = [s for s in stills if s != front]
        rest.sort(key=lambda s: (s.stem not in bad, s.stem))           # the failing views first
        for s in rest:
            tiles.append(_tile(s, tag + s.stem + ("  FAILS" if s.stem in bad else ""), s.stem in bad))
        n_f = len(fails) + sum(1 for k in bad if not any(k in f for f in fails))
        verdict_bits.append(f"{g['asset']}: " + (f"{n_f} fail(s): " + "; ".join((fails + [w for v in bad.values() for w in v])[:2])
                                                 if n_f else "the numbers pass and every still is a picture"))
    tiles = tiles[:MAX_TILES]
    if not tiles:
        return {"lane": lane, "file": None, "verdict": f"{lane}: nothing drawn", "failing": [], "runs": 0}
    rows = (len(tiles) + COLS - 1) // COLS
    sh = Image.new("RGB", (TILE[0] * COLS, TILE[1] * rows), (16, 18, 22))
    for i, t in enumerate(tiles):
        sh.paste(t, ((i % COLS) * TILE[0], (i // COLS) * TILE[1]))
    out_dir.mkdir(parents=True, exist_ok=True)
    f = out_dir / f"{name or lane}.jpg"
    sh = _banner(sh, f"{lane}: " + ", ".join(shown) + ("   [" + "; ".join(notes) + "]" if notes else ""))
    sh.save(f, quality=86)
    v = f"{lane}: " + " | ".join(verdict_bits)
    return {"lane": lane, "file": str(f), "verdict": v, "failing": failing, "runs": len(runs), "shows": shown,
            "notes": notes}


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in str(s))[:80] or "asset"


def sheets(rows: list[dict], out_dir: Path, kit_stills: list[Path] | None = None) -> list[dict]:
    """Every lane's sheet, the whole figure first. rows: the page's gate runs; the newest run of each asset and set is
    drawn (the older ones are on the page below)."""
    newest: dict = {}
    for g in rows:
        key = (asset_of(g)[0], g["set"])
        if key not in newest or g["run"] > newest[key]["run"]:
            newest[key] = g
    by_lane: dict = {}
    for g in newest.values():
        by_lane.setdefault(LANE_OF_SET.get(g["set"], g["set"]), []).append(g)
    if kit_stills:
        by_lane.setdefault("kit", []).append({"asset": "the kit's own project", "run": "kit", "set": "kit",
                                              "folder": str(kit_stills[0].parent), "fails": [],
                                              "stills": [str(s) for s in kit_stills]})
    out = []
    for lane in LANE_ORDER + sorted(k for k in by_lane if k not in LANE_ORDER):
        if lane in by_lane:
            runs = sorted(by_lane[lane], key=lambda g: asset_of(g)[0])
            one = sheet(lane, runs, out_dir)
            assets = sorted({asset_of(g)[0] for g in runs})
            if len(assets) > 1:                        # P0.7: a sheet for each asset, named from the asset it drew
                one["by_asset"] = [sheet(lane, [g for g in runs if asset_of(g)[0] == a], out_dir,
                                         name=f"{lane}__{_safe(a)}") for a in assets]
            out.append(one)
    return out


def main(argv: list[str]) -> int:
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else ROOT / "local" / "run" / "review_sheets" / "by_hand"
    folders = [Path(a) for a in argv if not a.startswith("--") and a != str(out)]
    rows = []
    for f in folders:
        j = _judged(f)
        rows.append({"asset": f.parent.parent.name, "run": f.name, "set": f.name[16:], "folder": f,
                     "fails": list(j.get("measurement_fails") or j.get("fails") or []),
                     "stills": sorted(p for p in f.glob("*.png"))})
    for s in sheets(rows, out):
        print(s["verdict"])
        print("   ", s["file"], "shows", ", ".join(s.get("shows") or []))
        for a in s.get("by_asset") or []:
            print("   ", a["file"], "shows", ", ".join(a.get("shows") or []))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
