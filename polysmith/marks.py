"""Marks: looking instead of training (section 2 of the plan, "Marks").

A mark is a point, a line, a region or a box, given on a named render of an asset and cast back onto its surface. The
judgement comes from whoever is looking (an assistant through the connector, a person in the window); the geometry is
Polysmith's own.

    mark.views   the standard renders for marking: six sides and a three-quarter view, each saved with its camera
    mark.add     a point, line, region or box on one view, in that picture's pixels, with a name and a purpose
    mark.lift    casts marks onto the mesh. Each pixel of a view shows one triangle (geom/cameras.id_buffer: the same
                 camera Blender rendered with), so a mark's pixels name its triangles exactly. Where several views mark the
                 same name as a region or box, each triangle takes the majority of the views that saw it; triangles no
                 view saw take their neighbours'; disagreement is counted and reported, not hidden. Points and lines are
                 the union of what each view marked.
    mark.list    what is marked, on which model, and what it landed on
    mark.clear   a mark taken off (moved under _moved\\, never deleted)

The lifting is written here from published ideas (render a mesh from many sides, mark or mask each picture, cast back
and vote: SAMesh, arXiv 2408.13679; DirectPart, 2026); no code was taken. See the licence ledger.

Marks are given on one model. A mark lifted on a model that has since changed (a later stage) is listed as lifted on
an earlier model; add it again on the new views.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import paths, store
from .geom import cameras
from .geom.meshio import Glb

KINDS = ("point", "line", "region", "box")
PURPOSES = ("", "hair", "cut", "hinge", "seam", "part", "loop", "collar", "loose_clothing", "defect", "test", "note")
COLOURS = [(255, 64, 160), (40, 200, 255), (255, 200, 30), (120, 255, 90), (190, 120, 255), (255, 120, 60)]


def marks_dir(aid: str) -> Path:
    return paths.ensure(store.folder(aid) / "marks")


def _mesh(model: Path):
    g = Glb.load(model)
    m = g.mesh()
    return m["P"], m["F"]


def view_camera(rec: dict, st: dict, view: str, size: int | None = None) -> dict:
    """The camera of a named mark view on this stage, framed exactly as mark.views and polysmith_look frame it (the
    same bounds, the same margin), at `size` pixels (768 unless said)."""
    lo, hi = Glb.load(store.model_of(rec, st["n"])).bounds()
    return cameras.named(view, lo, hi, int(size or cameras.DEFAULT_SIZE))


def ids_for(rec: dict, st: dict, cam: dict, P=None, F=None) -> np.ndarray:
    """The triangle under each pixel of this camera's picture, kept beside the looks (made once a camera)."""
    from .look import looks_dir
    import hashlib
    key = hashlib.sha1(json.dumps(cam, sort_keys=True).encode()).hexdigest()[:12]
    p = looks_dir(rec, st) / "_ids" / f"{cam.get('name', 'camera')}_{key}.npy"
    if p.is_file():
        return np.load(p)
    if P is None:
        P, F = _mesh(store.model_of(rec, st["n"]))
    ids, _depth = cameras.id_buffer(P, F, cam)
    paths.ensure(p.parent)
    np.save(p, ids.astype(np.int32))
    return ids


# ------------------------------------------------------------------------------------------------ mark.views
def views(aid: str, stage=None, extra: list | None = None, size: int = cameras.DEFAULT_SIZE, shading: str = "textured",
          who: str = "", say=None) -> dict:
    from . import look as lookmod
    rec = store.load(aid)
    st = store.find_stage(rec, stage)
    model = store.model_of(rec, st["n"])
    P, F = _mesh(model)
    lo, hi = P.min(0), P.max(0)
    names = list(cameras.MARK_VIEWS) + [v for v in (extra or []) if v not in cameras.MARK_VIEWS]
    d = lookmod.looks_dir(rec, st)
    shots = []
    for v in names:
        cam = lookmod.camera_for(v, lo, hi, size)
        shots.append({"camera": cam, "shading": shading, "file": str(d / (lookmod.shot_name(cam, shading, "", "rest") + ".png"))})
    r = lookmod.render(rec, st, shots, who=who, say=say)
    out = []
    for s in shots:
        cam = s["camera"]
        ids = ids_for(rec, st, cam, P, F)
        agree = silhouette_agreement(Path(s["file"]), ids)
        out.append({"view": cam["name"], "picture": s["file"], "size_px": cam["size"],
                    "triangles_seen": int(len(np.unique(ids[ids >= 0]))), "outline_agreement": agree})
    worst = min((o["outline_agreement"] for o in out if o["outline_agreement"] is not None), default=None)
    return {"asset": aid, "stage": store.stage_dir(rec, st).name, "views": out, "rendered": r.get("rendered"),
            "outline_agreement_worst": worst,
            "how_to_mark": "mark.add with view, name, kind (point, line, region, box) and points in that picture's pixels "
                           "([x, y], from its top-left corner); then mark.lift"}


def silhouette_agreement(png: Path, ids: np.ndarray) -> float | None:
    """How well Blender's picture and Polysmith's own triangle map agree on the outline (intersection over union of the
    two silhouettes). Near 1.0 means a mark drawn on the picture lands where Polysmith thinks it does."""
    try:
        from PIL import Image
        with Image.open(png) as im:
            if im.mode != "RGBA":
                return None
            a = np.asarray(im.getchannel("A"), dtype=np.uint8) > 127
    except Exception:  # noqa: BLE001
        return None
    b = ids >= 0
    if a.shape != b.shape:
        return None
    u = float((a | b).sum())
    return round(float((a & b).sum()) / u, 4) if u else None


# ------------------------------------------------------------------------------------------------ mark.add
def _points(points, size: int, normalized: bool) -> list[list[float]]:
    pts = []
    for p in points or []:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise store.StoreError("points: a list of [x, y] pairs")
        x, y = float(p[0]), float(p[1])
        if normalized:
            x, y = x * size, y * size
        if not (-1 <= x <= size + 1 and -1 <= y <= size + 1):
            raise store.StoreError(f"point [{p[0]}, {p[1]}] is outside the {size} x {size} picture")
        pts.append([round(x, 2), round(y, 2)])
    return pts


def add(aid: str, name: str, view: str, kind: str, points, who: str, purpose: str = "", width: float = 6.0,
        stage=None, normalized: bool = False, note: str = "", size: int | None = None) -> dict:
    rec = store.load(aid)
    st = store.find_stage(rec, stage)
    name = store.slug(name)
    if kind not in KINDS:
        raise store.StoreError(f"kind {kind!r} is not one of {', '.join(KINDS)}")
    if purpose not in PURPOSES:
        raise store.StoreError(f"purpose {purpose!r} is not one of {', '.join(p for p in PURPOSES if p)} (or empty)")
    cam = view_camera(rec, st, view, size)
    pts = _points(points, int(cam["size"]), normalized)
    need = {"point": 1, "line": 2, "region": 3, "box": 2}[kind]
    if len(pts) < need:
        raise store.StoreError(f"a {kind} needs at least {need} point(s)")
    m = rec.setdefault("marks", {}).setdefault(name, {"name": name, "purpose": purpose, "kind": kind, "views": [],
                                                      "created": store.now(), "created_by": who})
    if m["kind"] != kind:
        raise store.StoreError(f"the mark {name!r} is a {m['kind']}; a mark keeps one kind (use another name)")
    model = store.model_of(rec, st["n"])
    m["views"].append({"view": cam["name"], "camera": cam, "points": pts, "width": float(width),
                       "stage": store.stage_dir(rec, st).name, "model_sha256": store.sha256(model), "by": who,
                       "at": store.now(), "note": note})
    if purpose and not m.get("purpose"):
        m["purpose"] = purpose
    store.save(rec)
    return {"mark": name, "kind": kind, "views": [v["view"] for v in m["views"]], "stage": store.stage_dir(rec, st).name,
            "next": "mark.lift to cast it onto the mesh"}


# ------------------------------------------------------------------------------------------------ mark.lift
def pixel_mask(v: dict) -> np.ndarray:
    """The pixels a mark covers on its view, drawn exactly as given (Pillow)."""
    from PIL import Image, ImageDraw
    size = int(v["camera"]["size"])
    img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    pts = [tuple(p) for p in v["points"]]
    w = max(1.0, float(v.get("width") or 6))
    kind = v["kind"]
    if kind == "point":
        for x, y in pts:
            r = max(2.0, w / 2)
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    elif kind == "line":
        d.line(pts, fill=255, width=int(round(w)), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = w / 2
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    elif kind == "region":
        d.polygon(pts, fill=255)
    elif kind == "box":
        (x0, y0), (x1, y1) = pts[0], pts[1]
        d.rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], fill=255)
    return np.asarray(img) > 0


def _neighbours(F: np.ndarray, P: np.ndarray):
    """Triangle pairs that share an edge (on welded positions)."""
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    q = np.round(P / (diag * 1e-6)).astype(np.int64)
    _, vid = np.unique(q, axis=0, return_inverse=True)
    FV = vid.ravel()[F]
    E = np.concatenate([FV[:, [0, 1]], FV[:, [1, 2]], FV[:, [2, 0]]])
    E.sort(axis=1)
    tri = np.tile(np.arange(len(F)), 3)
    order = np.lexsort((E[:, 1], E[:, 0]))
    Es, ts = E[order], tri[order]
    same = (Es[1:] == Es[:-1]).all(1)
    return np.stack([ts[:-1][same], ts[1:][same]], 1)


def lift(aid: str, names: list | None = None, who: str = "") -> dict:
    rec = store.load(aid)
    allm = rec.get("marks") or {}
    todo = [store.slug(n) for n in (names or list(allm))]
    missing = [n for n in todo if n not in allm]
    if missing:
        raise store.StoreError(f"no mark {', '.join(missing)}; mark.list shows them")
    out = []
    for name in todo:
        m = allm[name]
        by_stage: dict = {}
        for v in m["views"]:
            by_stage.setdefault(v["stage"], []).append(v)
        stage_name = m["views"][-1]["stage"]                 # the newest model this mark was given on
        vs = by_stage[stage_name]
        st = store.find_stage(rec, stage_name)
        model = store.model_of(rec, st["n"])
        P, F = _mesh(model)
        nF = len(F)
        marked = np.zeros(nF, np.int32)
        seen = np.zeros(nF, np.int32)
        per_view = []
        for v in vs:
            ids = ids_for(rec, st, v["camera"], P, F)
            mask = pixel_mask({**v, "kind": m["kind"]})
            hit = np.unique(ids[mask & (ids >= 0)])
            vis = np.unique(ids[ids >= 0])
            marked[hit] += 1
            seen[vis] += 1
            # a check that does not lean on the triangle map: each hit triangle's centre, projected back through the
            # same camera, lies on the mark or within the triangle's own size of it (a wide triangle only grazed by a
            # thin line has its centre off the line by up to its own width)
            back = None
            if len(hit):
                tri = cameras.project(P[F[hit]].reshape(-1, 3), v["camera"]).reshape(-1, 3, 3)
                cen = tri[:, :, :2].mean(1)
                ext = np.linalg.norm(tri[:, :, :2] - cen[:, None, :], axis=2).max(1)
                my, mx = np.nonzero(mask)
                pts = np.stack([mx + 0.5, my + 0.5], 1)
                if len(pts) > 6000:
                    pts = pts[np.linspace(0, len(pts) - 1, 6000).astype(np.int64)]
                dmin = np.full(len(cen), np.inf)
                for k in range(0, len(cen), 256):
                    d = cen[k:k + 256, None, :] - pts[None, :, :]
                    dmin[k:k + 256] = np.sqrt((d * d).sum(2).min(1))
                within = dmin <= ext + 1.5
                back = {"share": round(float(within.mean()), 4), "median_px": round(float(np.median(dmin)), 2),
                        "triangle_median_px": round(float(np.median(ext)), 2)}
            per_view.append({"view": v["view"], "pixels": int(mask.sum()),
                             "pixels_on_model": int((mask & (ids >= 0)).sum()), "triangles": int(len(hit)),
                             "centres_back_on_mark": back})
        disagree = filled = 0
        if m["kind"] in ("region", "box") and len(vs) > 1:
            sel = (marked * 2 > seen) & (seen > 0)
            disagree = int(((marked > 0) & (marked < seen)).sum())
            unseen = seen == 0
            if unseen.any():
                nb = _neighbours(F, P)
                lab = sel.astype(np.float64)
                known = ~unseen
                for _ in range(64):
                    if known.all():
                        break
                    s_ = np.zeros(nF)
                    c_ = np.zeros(nF)
                    a, b = nb[:, 0], nb[:, 1]
                    ka, kb = known[a], known[b]
                    np.add.at(s_, b[ka], lab[a[ka]])
                    np.add.at(c_, b[ka], 1)
                    np.add.at(s_, a[kb], lab[b[kb]])
                    np.add.at(c_, a[kb], 1)
                    newly = (~known) & (c_ > 0)
                    if not newly.any():
                        break
                    lab[newly] = (s_[newly] / c_[newly] > 0.5).astype(np.float64)
                    known |= newly
                    filled += int(newly.sum())
                sel = lab > 0.5
        else:
            sel = marked > 0
        faces = np.nonzero(sel)[0]
        C = P[F[faces]].mean(1) if len(faces) else np.zeros((0, 3))
        landed = {"stage": stage_name, "model_sha256": store.sha256(model), "triangles": int(len(faces)),
                  "views": per_view, "disagree": disagree, "filled_unseen": filled, "lifted": store.now(), "by": who}
        if len(faces):
            landed["centre_m"] = [round(float(x), 4) for x in C.mean(0)]
            landed["bounds_m"] = [[round(float(x), 4) for x in C.min(0)], [round(float(x), 4) for x in C.max(0)]]
        f = marks_dir(aid) / f"{name}.lift.json"
        if f.exists():
            store.move_aside(aid, f, f"relifted_{name}")
        f.write_text(json.dumps({**landed, "mark": name, "faces": faces.tolist()}), encoding="utf-8")
        m["lifted"] = landed
        line = (f"{name}: landed on {len(faces):,} triangle(s) of {stage_name}"
                + (f", centred at x {landed['centre_m'][0]:.3f}, y {landed['centre_m'][1]:.3f}, z {landed['centre_m'][2]:.3f} m"
                   if len(faces) else " - it touched no triangle (was it drawn on the model?)")
                + (f"; {disagree} triangle(s) the views disagreed on" if disagree else "")
                + (f"; {filled} unseen triangle(s) took their neighbours' answer" if filled else ""))
        out.append({**landed, "mark": name, "line": line})
    store.save(rec)
    return {"asset": aid, "marks": out, "lines": [o["line"] for o in out]}


def faces_of(aid: str, name: str) -> tuple[list[int], dict]:
    f = marks_dir(aid) / f"{store.slug(name)}.lift.json"
    if not f.is_file():
        return [], {}
    d = json.loads(f.read_text(encoding="utf-8"))
    return d.get("faces") or [], d


def listing(aid: str) -> dict:
    rec = store.load(aid)
    cur = store.current_stage(rec)
    cur_sha = (cur or {}).get("output", {}).get("sha256")
    rows = []
    for name, m in (rec.get("marks") or {}).items():
        lf = m.get("lifted") or {}
        rows.append({"mark": name, "kind": m["kind"], "purpose": m.get("purpose"),
                     "views": [f"{v['view']} ({v['stage']})" for v in m["views"]],
                     "lifted": ({"triangles": lf.get("triangles"), "stage": lf.get("stage"),
                                 "on_current_model": lf.get("model_sha256") == cur_sha, "centre_m": lf.get("centre_m")}
                                if lf else None)})
    return {"asset": aid, "marks": rows}


def clear(aid: str, names: list, who: str) -> dict:
    rec = store.load(aid)
    gone = []
    for n in [store.slug(x) for x in names or []]:
        m = (rec.get("marks") or {}).pop(n, None)
        if m is None:
            continue
        f = marks_dir(aid) / f"{n}.lift.json"
        moved = str(store.move_aside(aid, f, f"cleared_{n}")) if f.exists() else None
        rec.setdefault("history", []).append({"at": store.now(), "who": who, "did": "mark.clear", "mark": m,
                                              "moved": moved})
        gone.append(n)
    store.save(rec)
    return {"cleared": gone, "kept": list((rec.get("marks") or {}).keys())}


# ------------------------------------------------------------------------------------------------ drawn over a look
def overlay(rec: dict, st: dict, cam: dict, png: Path) -> dict | None:
    """The look with every mark drawn on it: the lifted triangles tinted where this camera sees them (on the same model),
    and, on the view a mark was given on, its strokes as given. Returns None when there is nothing to draw."""
    from PIL import Image, ImageDraw
    model = store.model_of(rec, st["n"])
    sha = store.sha256(model)
    marks = rec.get("marks") or {}
    todo = []
    for i, (name, m) in enumerate(marks.items()):
        lf = m.get("lifted") or {}
        given = [v for v in m["views"] if v["model_sha256"] == sha and v["view"] == cam.get("name")
                 and int(v["camera"]["size"]) == int(cam["size"])]
        if lf.get("model_sha256") == sha or given:
            todo.append((i, name, m, lf.get("model_sha256") == sha, given))
    if not todo:
        return None
    with Image.open(png) as im:
        base = im.convert("RGBA")
    bg = Image.new("RGBA", base.size, (44, 46, 52, 255))
    bg.alpha_composite(base)
    tint = np.zeros((base.size[1], base.size[0], 4), np.uint8)
    ids = None
    drawn = []
    for i, name, m, lifted, given in todo:
        col = COLOURS[i % len(COLOURS)]
        if lifted:
            faces, _d = faces_of(rec["id"], name)
            if ids is None:
                ids = ids_for(rec, st, cam)
            if faces and ids.shape == tint.shape[:2]:
                hit = np.isin(ids, np.asarray(faces)) & (ids >= 0)
                tint[hit] = (*col, 150)
                drawn.append({"mark": name, "pixels": int(hit.sum()), "as": "lifted"})
    over = Image.fromarray(tint, "RGBA")
    bg.alpha_composite(over)
    d = ImageDraw.Draw(bg, "RGBA")
    for i, name, m, lifted, given in todo:
        col = COLOURS[i % len(COLOURS)]
        for v in given:
            pts = [tuple(p) for p in v["points"]]
            w = int(max(1, round(float(v.get("width") or 6) / 3)))
            if m["kind"] == "line":
                d.line(pts, fill=(*col, 255), width=w)
            elif m["kind"] == "point":
                for x, y in pts:
                    d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=(*col, 255), width=2)
            elif m["kind"] == "region":
                d.polygon(pts, outline=(*col, 255))
            elif m["kind"] == "box":
                (x0, y0), (x1, y1) = pts[0], pts[1]
                d.rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], outline=(*col, 255), width=2)
            drawn.append({"mark": name, "as": "given here"})
        d.text((8, 8 + 14 * i), name, fill=(*col, 255))
    out = png.with_name(png.stem + "_marks.png")
    bg.convert("RGB").save(out)
    return {"picture": str(out), "marks": drawn}
