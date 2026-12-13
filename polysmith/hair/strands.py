"""R6, hair.strands: guide strands, grown from the scalp along hair.field's directions to the hair's edge.

Written here from the older published pieces (strands grown from the scalp along an orientation field and kept inside
the hair's volume: Paris et al. 2004; Luo et al. 2012 and 2013), with arXiv 2608.13679's second seeding:

  seeds    spread evenly by area over the scalp (the template's skin with hair over it), half a millimetre out; none under
           a braid (a braid stays solid shell)
  step     every strand moves together, a fixed real step at a time, along the field where it is (its nearest points'
           directions, the sign taken to agree with the strand's own last step), with a little of its last step kept so
           it bends smoothly
  stop     where it leaves the hair: further than EDGE_MM from the hair's surface (past its edge), below its lowest
           point, at a braid, or at the longest a strand may be. A strand that rises above the hair's outer surface is
           put back just under it, so hair lying flat on the head (a layer a few millimetres thick) is followed, not left. A strand that would enter the
           head is put back on the skin, a millimetre out, and goes on.
  gaps     every point of the field that no strand passes near seeds one more strand there, traced both ways, so
           hair that the scalp seeds never reach (a long fall over the shoulders) has guides too

Thousands of guide strands, not tens of thousands: cards need fewer. Saved as arrays (strands.npz) and, on the computer
that has Blender, as Blender hair curves (blender/hair_curves.py).
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from . import common as C

SEEDS = {"crowd": 600, "named": 1500, "principal": 3000, "film": 5000}
STEP_MM = 2.5
MAX_LEN_M = 0.9
EDGE_MM = 6.0            # further than this from the hair's surface: the strand has gone past the hair's edge
IN_MM = 0.3              # a strand that rises above the hair's surface is put back this far under it
INERTIA = 0.35
GAP_MM = 5.0             # a field point no strand passes within this seeds one more
GAP_MAX = 1500
BRAID_MM = 4.0          # a strand ends this close to a braid; no strand starts in one
SCALP_LAYER_MM = 8.0    # build R: over the scalp, this layer is hair even where the generated model has no hair surface
                        # (open at the back, or hair painted as skin): seeds there died at once (the first subject grew
                        # 1,263 strands from 6,000 seeds; the wavy subject's back was bare)


def seed_scalp(Pt: np.ndarray, Fsc: np.ndarray, n: int, rng) -> tuple[np.ndarray, np.ndarray]:
    A = C.face_areas(Pt, Fsc)
    f = rng.choice(len(Fsc), size=n, p=A / A.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    w = np.c_[1 - s, s * (1 - r2), s * r2]
    P = (Pt[Fsc[f]] * w[:, :, None]).sum(1)
    N = C.face_normals(Pt, Fsc)[f]
    return P, N


class Volume:
    """The hair's volume as the strands see it: inside the split hair's outer surface, outside the head."""

    def __init__(self, Ph, Fh, Pt, Fs, k, braid_pts: np.ndarray | None = None, scalp: tuple | None = None):
        self.Ph, self.Fh, self.Pt, self.Fs = Ph, Fh, Pt, Fs
        self.qsc = C.MeshQuery(scalp[0], scalp[1]) if scalp is not None and len(scalp[1]) else None
        self.Nsc = C.face_normals(scalp[0], scalp[1]) if self.qsc is not None else None
        self.kept_by_scalp = 0
        self.braid = cKDTree(braid_pts) if braid_pts is not None and len(braid_pts) else None
        self.Nh = C.face_normals(Ph, Fh)
        self.Ns = C.face_normals(Pt, Fs)
        self.qh = C.MeshQuery(Ph, Fh)
        self.qs = C.MeshQuery(Pt, Fs)
        self.mm = 0.001 / k
        self.ymin = float(Ph[:, 1].min())

    def outside_hair(self, X):
        """(points kept inside the hair, past its edge). A point that rises above the hair's outer surface is put back
        just under it (hair lying flat on the head is a layer a few millimetres thick: a strand runs along it rather
        than out of it); a point whose nearest hair is further than EDGE_MM has gone past the hair's edge."""
        q, f, d = self.qh.closest(X, k=4)
        n = self.Nh[f]
        above = ((X - q) * n).sum(1)
        X = X.copy()
        up = (above > 0) & (d < 2 * EDGE_MM * self.mm)
        X[up] = X[up] - n[up] * (above[up] + IN_MM * self.mm)[:, None]   # back under, along the normal only
        out = (d > EDGE_MM * self.mm) | (X[:, 1] < self.ymin - 2 * self.mm)
        if self.qsc is not None:
            # build R: over the scalp a layer of hair, whether or not the generated model has a surface there; a strand
            # in it with no hair surface near is held inside the layer
            qs, fs, ds = self.qsc.closest(X, k=4)
            hs = ((X - qs) * self.Nsc[fs]).sum(1)
            in_layer = (ds < SCALP_LAYER_MM * self.mm) & (hs > -1.0 * self.mm)
            lift = in_layer & (d > EDGE_MM * self.mm) & (hs > 0.75 * SCALP_LAYER_MM * self.mm)
            X[lift] = X[lift] - self.Nsc[fs[lift]] * (hs[lift] - 0.75 * SCALP_LAYER_MM * self.mm)[:, None]
            self.kept_by_scalp += int((out & in_layer).sum())
            out &= ~in_layer
        if self.braid is not None:                       # hair that reaches a braid ends there: the braid stays solid
            out |= self.braid.query(X)[0] < BRAID_MM * self.mm
        return X, out

    def push_out_of_head(self, X):
        q, f, d = self.qs.closest(X, k=4)
        inside = ((X - q) * self.Ns[f]).sum(1) < 0
        inside &= d < 40 * self.mm                       # far below the head's open neck nothing is "inside"
        X = X.copy()
        X[inside] = q[inside] + self.Ns[f[inside]] * self.mm
        return X, inside


LOOP_STEPS = 12          # a strand's headway is judged over this many steps (3 cm)
LOOP_HEADWAY = 0.35      # less than this share of the way walked over them: it is going round, and stops


def trace(starts: np.ndarray, d0: np.ndarray, X: np.ndarray, V: np.ndarray, vol: Volume, k: float,
          max_len_m: float = MAX_LEN_M, tree=None) -> list[np.ndarray]:
    """Grow strands from starts (initial directions d0); all together. Returns one polyline each."""
    from .field import at
    tree = tree or cKDTree(X)
    h = STEP_MM * 0.001 / k
    steps = int(max_len_m / (STEP_MM * 0.001))
    pos = starts.copy()
    prev = d0 / np.maximum(np.linalg.norm(d0, axis=1, keepdims=True), 1e-12)
    traj = np.zeros((len(pos), steps + 1, 3))
    traj[:, 0] = pos
    length = np.ones(len(pos), np.int64)
    alive = np.ones(len(pos), bool)
    loops = trace.loops
    for s in range(steps):
        idx = np.nonzero(alive)[0]
        if not len(idx):
            break
        v = at(pos[idx], X, V, tree)
        sg = np.sign((v * prev[idx]).sum(1))
        sg[sg == 0] = 1
        v = v * sg[:, None]
        nv = (1 - INERTIA) * v + INERTIA * prev[idx]
        nv /= np.maximum(np.linalg.norm(nv, axis=1, keepdims=True), 1e-12)
        newp = pos[idx] + h * nv
        newp, _ = vol.push_out_of_head(newp)
        newp, out = vol.outside_hair(newp)
        if s <= 2:
            out[:] = False
        out |= np.linalg.norm(newp - pos[idx], axis=1) < 0.25 * h     # held in place: it has nowhere to go
        # caught in a loop (pushed out, field back in, round again): over the last LOOP_STEPS steps it has made less than
        # LOOP_HEADWAY of the way it walked; it stops, and the loop is cut off below
        if s + 1 >= LOOP_STEPS:
            back = traj[idx, s + 1 - LOOP_STEPS]
            looped = np.linalg.norm(newp - back, axis=1) < LOOP_HEADWAY * LOOP_STEPS * h
            looped &= ~out
            if looped.any():
                li = idx[looped]
                length[li] = np.maximum(s + 2 - LOOP_STEPS, 1)   # keep the strand up to where the loop began
                out |= looped
                loops[0] += int(looped.sum())
        keep = idx[~out]
        traj[keep, s + 1] = newp[~out]
        length[keep] = s + 2
        pos[keep] = newp[~out]
        prev[idx] = nv
        alive[idx[out]] = False
    return [traj[i, :length[i]].copy() for i in range(len(pos))]


trace.loops = [0]          # strands stopped for going round in a loop, counted for the run's result


def grow(field: dict, split: dict, Pt: np.ndarray, Fs: np.ndarray, Fsc: np.ndarray, k: float, tier: str,
         braid_faces: np.ndarray | None, seed: int = 7, say=None) -> dict:
    say = say or (lambda m: None)
    trace.loops[0] = 0
    rng = np.random.default_rng(seed)
    mm = 0.001 / k
    X, V = field["X"], field["V"]
    tree = cKDTree(X)
    Ph, Fh = split["P"], split["F"]
    braid_pts = Ph[Fh[braid_faces]].mean(1) if braid_faces is not None and len(braid_faces) else None
    vol = Volume(Ph, Fh, Pt, Fs, k, braid_pts, scalp=(Pt, Fsc))
    n = SEEDS.get(tier, 3000)
    sp, sn = seed_scalp(Pt, Fsc, n, rng)
    sp = sp + sn * 0.5 * mm
    skipped_braid = 0
    if braid_faces is not None and len(braid_faces):
        bc = Ph[Fh[braid_faces]].mean(1)
        _, hf, _ = C.closest_on_mesh(Ph, Fh, sp, k=4)
        in_b = np.isin(hf, braid_faces) | (cKDTree(bc).query(sp)[0] < 4 * mm)
        skipped_braid = int(in_b.sum())
        sp, sn = sp[~in_b], sn[~in_b]
    from .field import at
    d0 = at(sp, X, V, tree)
    d0 = np.where(((d0 * sn).sum(1) < 0)[:, None], d0 - 2 * (d0 * sn).sum(1, keepdims=True) * sn, d0)
    say(f"hair.strands: growing {len(sp):,} strands from the scalp")
    roots = trace(sp, d0, X, V, vol, k, tree=tree)
    roots = [s for s in roots if len(s) >= 5]
    # gaps: field points no strand passes near
    pts = np.concatenate(roots) if roots else np.zeros((0, 3))
    gap_strands = []
    if len(pts):
        d, _ = cKDTree(pts).query(X[field["kind"] != 2])
        cand = X[field["kind"] != 2][d > GAP_MM * mm]
        if braid_pts is not None and len(cand):
            cand = cand[cKDTree(braid_pts).query(cand)[0] > 2 * BRAID_MM * mm]
        if len(cand):
            cand = cand[rng.permutation(len(cand))[:GAP_MAX]]
            # thin the candidates so two gap strands do not start side by side
            keep, taken = [], cKDTree(cand)
            used = np.zeros(len(cand), bool)
            for i in range(len(cand)):
                if used[i]:
                    continue
                keep.append(i)
                used[taken.query_ball_point(cand[i], GAP_MM * mm)] = True
            cand = cand[keep]
            dv = at(cand, X, V, tree)
            fwd = trace(cand, dv, X, V, vol, k, tree=tree)
            back = trace(cand, -dv, X, V, vol, k, tree=tree)
            for f, b in zip(fwd, back):
                s = np.r_[b[::-1], f[1:]]
                if len(s) >= 5:
                    gap_strands.append(s)
    strands = [smooth(x) for x in roots + gap_strands]
    say(f"hair.strands: {len(roots):,} from the scalp, {len(gap_strands):,} more where none passed")
    lens = np.array([np.linalg.norm(np.diff(s, axis=0), axis=1).sum() for s in strands]) * k
    # curl: how far a strand turns per centimetre, over chords a centimetre long (a straight strand ~0; the steps' own
    # small corrections, a fraction of a millimetre, do not count)
    turn = []
    per = max(2, int(round(10.0 / STEP_MM)))
    for s in strands[::max(1, len(strands) // 800)]:
        c = s[::per]
        if len(c) < 4:
            continue
        dd = np.diff(c, axis=0)
        dd /= np.maximum(np.linalg.norm(dd, axis=1, keepdims=True), 1e-12)
        ang = np.arccos(np.clip((dd[1:] * dd[:-1]).sum(1), -1, 1))
        turn.append(ang.sum() / max(len(dd) - 1, 1))
    pts = np.concatenate(strands)
    d, _ = cKDTree(pts).query(X[field["kind"] != 2])
    res = {"strands": int(len(strands)), "from_scalp": int(len(roots)), "gap_strands": int(len(gap_strands)),
           "seeds": int(n), "seeds_skipped_under_braids": skipped_braid,
           "length_m": {"median": round(float(np.median(lens)), 3), "p90": round(float(np.percentile(lens, 90)), 3),
                        "max": round(float(lens.max()), 3)},
           "points": int(len(pts)), "step_mm": STEP_MM, "stopped_going_round": int(trace.loops[0]),
           "steps_kept_by_the_scalp_layer": int(vol.kept_by_scalp), "scalp_layer_mm": SCALP_LAYER_MM,
           "field_points_with_a_strand_within_5mm": round(float((d <= GAP_MM * mm).mean()), 3),
           "turn_deg_per_cm": round(float(np.degrees(np.median(turn))), 2) if turn else None}
    return {"strands": strands, "from_scalp": np.r_[np.ones(len(roots), bool), np.zeros(len(gap_strands), bool)],
            "res": res}


def smooth(s: np.ndarray, rounds: int = 3) -> np.ndarray:
    """Each inner point moved halfway toward its two neighbours' middle, a few times; the ends stay."""
    s = s.copy()
    if len(s) < 3:
        return s
    for _ in range(rounds):
        s[1:-1] = 0.5 * s[1:-1] + 0.25 * (s[:-2] + s[2:])
    return s


def pack(strands: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    counts = np.array([len(s) for s in strands], np.int64)
    return np.concatenate(strands).astype(np.float32), counts


def unpack(points: np.ndarray, counts: np.ndarray) -> list[np.ndarray]:
    out, o = [], 0
    for c in counts:
        out.append(points[o:o + c].astype(np.float64))
        o += c
    return out


def picture(strands, S: dict, hair_faces: np.ndarray, d, name: str = "strands", size: int = 512, every: int = 2):
    """The strands drawn over the target with its hair taken away (so the head and body hide what is behind them), from
    the six views; root dark, tip light."""
    from PIL import Image, ImageDraw
    from ..geom import cameras
    from ..head import render
    from .pictures import VIEWS, cam, frame, grid
    keep = np.ones(len(S["F"]), bool)
    keep[hair_faces] = False
    F = S["F"][keep]
    c, r = frame(S["P"])
    tex = [np.asarray(x) if x is not None else None for x in S["textures"]]
    ims = []
    for _n, az, el in VIEWS:
        cm = cam(az, el, c, r, size)
        base = render.render(S["P"], F, cm, S["UV"], tex, S["face_material"][keep], shade=0.5)
        im = Image.fromarray(base["rgb"])
        dr = ImageDraw.Draw(im)
        depth, fa = base["depth"], base["face_at"]
        tol = 0.002 * r
        for s_ in strands[::every]:
            pr = cameras.project(s_[::2], cm)
            xi = np.clip(pr[:, 0].astype(int), 0, size - 1)
            yi = np.clip(pr[:, 1].astype(int), 0, size - 1)
            vis = ~((fa[yi, xi] >= 0) & (pr[:, 2] > depth[yi, xi] + tol))
            n = len(pr)
            for part in range(3):
                a, b = part * n // 3, min(n, (part + 1) * n // 3 + 1)
                col = [(70, 25, 95), (140, 70, 170), (215, 160, 235)][part]
                seg = pr[a:b, :2]
                v = vis[a:b]
                run = []
                for p, ok in zip(seg.tolist(), v.tolist()):
                    if ok:
                        run.append(tuple(p))
                    elif len(run) > 1:
                        dr.line(run, fill=col, width=1)
                        run = []
                    else:
                        run = []
                if len(run) > 1:
                    dr.line(run, fill=col, width=1)
        ims.append(np.asarray(im))
    p = d / f"{name}.png"
    grid(ims).save(p)
    return p
