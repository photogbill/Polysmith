"""R7, hair.cards: strips of textured hair that break the silhouette, the fringe and the ends, over a thin shell.

Written here from the published card recipes, read as reference only (Koh and Huang 2001, strips; Ward et al. 2007;
DiffHairCard 2025: cluster, fit strips, a second clustering of the textures, a cap and crossed strips). No code was
copied; Strands2Cards has no licence and was not opened.

  cluster   the guide strands, each resampled to the same number of points along its length, grouped by shape
            (k-means on the points, the roots counting double)
  strips    one per cluster along the cluster's mean strand, as wide as the cluster across it (its members' spread,
            85th percentile, tapering to the tip), turned to face out from the head; a second strip crossed through it
            where the cluster is thicker than half its width
  textures  each cluster's strands drawn into its strip's own frame (across, along), each guide with a few child hairs
            beside it as Blender's clump nodes would make: colour (root darker; the atlas in the hair's light colour, each
            strip's vertex colour bringing it to the hair's own colour where it lies), cut-out, depth from how far each hair
            sits out of the strip's plane (as a normal map), the direction along the strip (flow) and root to tip
  sharing   the textures clustered a second time on their cut-out, so strips share them; one atlas
  cap       the scalp under the hair, half a millimetre out, with a dense hair tile and a soft edge at the hairline,
            so no skin shows between strips
  shell     the shell, two millimetres in, under it all
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.cluster.vq import kmeans2
from scipy.spatial import cKDTree

from . import common as C

CARDS = {"crowd": 40, "named": 120, "principal": 220, "film": 360}
SEGMENTS = 12
WAVY_SEGMENTS = 24              # C7: a wavy clump's strip gets this many, so a wave of a few centimetres survives
WAVY_MM = 2.0                   # C7: a clump whose strands wave more than this (median amplitude) is wavy
SAMPLES = 12
TILE = (128, 512)               # one card texture: across x along
SHARED = 31                     # card textures in the atlas (one more slot is the cap's)
ATLAS_COLS = 8
CHILDREN = 7                    # child hairs drawn beside each guide
WIDTH_MM = (4.0, 45.0)
ROUGHNESS = 0.65                # L2's starting sheen for the strips too: rougher, half the anisotropy (was 0.7)
ANISOTROPY = 0.35
MAX_WIDTH_MM = {"crowd": 30.0, "named": 24.0, "principal": 18.0, "film": 14.0}   # L3: no strip wider (to start)
EDGE_ZONE_MM = 12.0             # a strip this close to the outline or hairline is held to EDGE_WIDTH_SHARE of the limit
EDGE_WIDTH_SHARE = 0.5
FEATHER_POWER = 0.5             # how hard a tile's cut-out fades where its strands thin out across it
CROSS_AT = 0.8                  # a crossed strip where the cluster's thickness passes this share of its width
SHELL_IN_MM = 2.0
CAP_OUT_MM = 0.5
CAP_EDGE_MM = 5.0
FULL_AREA_M2 = 0.35            # the hair surface the tier's strip count is for
AREA_SHARE = 1.0               # set per run: this hair's area over FULL_AREA_M2 (at most 1)
# build R, item 3 (set per run by hair.cards for a principal person; off below): layered strips
ROOT_FADE = 0.0                # each strip fades in over this share of its length from the root (a strip that starts on
                               # the crown has no blunt end: the stepping blocks of run 20261212-211010)
ROOT_TAPER = 0.2               # the root's width as a share of the strip's, rising to full over the fade
ROOT_ALPHA = 0.85              # and its alpha (kept high: a hashed fade speckles)
LAYERS = False                 # a base layer lying flat along the flow over the crown, and flyaways at the outline
BASE_STRIPS = 110              # for a full head (scaled by AREA_SHARE): 70 left bands behind the crown
BASE_LEN_MM = 140.0            # 85 stopped short of the back of the head
STRIP_LIFT_MM = 2.6            # every strip at least this far over the scalp (the cap lies at 1.5)
JAW_SHORT_MM = 70.0            # a strip shorter than this
JAW_BELOW_MM = 50.0            # whose middle hangs this far below the head's middle, in front of it, is left out
JAW_KNOT_DEG = None            # when set (hair.cards jaw_knots_deg, 150 tried): a strip of any length bending more than this
                               # where it hangs below the jaw in front is left out too. Off: on the wavy subject it took
                               # the clump away (run 20261213-034700) and with it the swept lock, bare 0.23 to 0.40
BASE_WIDTH_MM = (24.0, 14.0)   # root, tip
BASE_LIFT_MM = 2.1             # over the scalp: above the inner cap (1.5) and under the lifted strips (2.6); at 1.0 every base strip hid under the cap
FLYAWAYS = 40
FLY_WIDTH_MM = 2.5
FLY_OUT_MM = (2.0, 5.0)
FLY_ALPHA = 0.7
# build R, item 4: curl strips' spines wound loosely round their own path (radius mm, pitch mm), so the outline bumps
CURL_SPINE = None
CROWN_SMOOTH = True            # build R: over the crown, every strip to one smooth height (with LAYERS)
CROWN_R_MM = 70.0              # the crown's circle seen from above (reads.crown_step's radius)
CROWN_BLEND = (1.0, 1.3)       # full inside this share of the radius, none beyond the other: the groom's own heights there (at 0.85 the steps stayed in the circle's outer band, run 20261213-080224)
CROWN_FIELD_MM = 30.0          # the height field: a Gaussian of this width over the strips' heights above the scalp (wider than a strip: at 12 bands of 12 mm strips kept 5 mm apart)
CROWN_UPPER_SD = 0.0           # the field sits this many local spreads over the strips' mean height (1.0 raised the
                               # wavy subject's cap 26 mm and crumpled it, 25.8 degrees, limit 25: run 20261213-090655)
CROWN_DOWN_MAX_MM = None       # when set, no strip comes down more than this. Off: at 8 the first subject's crown went
                               # from 27 mm (passing) back to 39, and the wavy subject's side gained only 0.002
CROWN_SPREAD_MM = 1.0          # a strip keeps at most this much of its own height above or below the field (its layer;
                               # 1.5 left the first subject's crown a 32 mm line of steps, limit 30)
CROWN_UNDER_MM = (1.5, 2.5)    # the base layer this far under the field, the inner cap this far (never lower than their
                               # own heights): a gap between strips shows hair at about the same depth, not a 4 mm drop
CURL_POINTS_PER_TURN = 6        # spine points per coil turn (a turn with two points draws a zigzag)


def resample(s: np.ndarray, n: int) -> np.ndarray:
    seg = np.linalg.norm(np.diff(s, axis=0), axis=1)
    L = np.r_[0, np.cumsum(seg)]
    if L[-1] <= 0:
        return np.repeat(s[:1], n, 0)
    t = np.linspace(0, L[-1], n)
    return np.stack([np.interp(t, L, s[:, c]) for c in range(3)], 1)


def wave(s: np.ndarray, k: float, n: int = 64) -> tuple[float, float, float]:
    """C7: a strand's wave, measured along it: its sideways departure from its own smoothed path (a moving average a
    sixth of its length), on the departure's main direction; (amplitude mm, period mm, phase at the root) of the
    strongest frequency."""
    mm = 0.001 / k
    r = resample(s, n)
    L = float(np.linalg.norm(np.diff(s, axis=0), axis=1).sum())
    w = max(3, n // 6) | 1
    ker = np.ones(w) / w
    sm = np.stack([np.convolve(np.pad(r[:, c], (w // 2, w // 2), mode="edge"), ker, "valid") for c in range(3)], 1)
    d = r - sm
    vt = np.linalg.svd(d - d.mean(0), full_matrices=False)[2]
    x = d @ vt[0]
    X = np.fft.rfft(x * np.hanning(n))
    f = int(np.argmax(np.abs(X[1:]))) + 1
    return float(np.sqrt(2) * x.std() / mm), float(L / f / mm), float(np.angle(X[f]))


def strip_frame(spine: np.ndarray, centre: np.ndarray):
    T = np.gradient(spine, axis=0)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
    out = spine - centre
    out = out - T * (out * T).sum(1, keepdims=True)
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
    B = np.cross(T, out)
    B /= np.maximum(np.linalg.norm(B, axis=1, keepdims=True), 1e-12)
    return T, out, B


class CrownField:
    """Build R: the strips' height over the scalp across the crown, smoothed: H(point) and the blend weight w(point).
    Heights are along the scalp's normal; the crown is the scalp's highest point, its circle judged from above."""

    def __init__(self, q: np.ndarray, h: np.ndarray, crown: np.ndarray, mm: float):
        self.mm, self.crown = mm, np.asarray(crown, float)
        self.R = CROWN_R_MM * mm
        # a curl strip's coils swing its largest radius either side of its spine: what lies under keeps clear of them
        self.clear = (1.3 * CURL_SPINE[0] * mm) if CURL_SPINE is not None else 0.0
        w = self.weight(q)
        keep = w > 0
        self.q, self.h = q[keep], h[keep]
        self.tree = cKDTree(self.q) if len(self.q) else None

    def weight(self, p: np.ndarray) -> np.ndarray:
        r = np.hypot(p[:, 0] - self.crown[0], p[:, 2] - self.crown[2])
        a, b = CROWN_BLEND[0] * self.R, CROWN_BLEND[1] * self.R
        up = p[:, 1] > self.crown[1] - self.R          # the top of the head, not hair hanging below the circle
        return np.where(up, np.clip((b - r) / (b - a), 0.0, 1.0), 0.0)

    def H(self, p: np.ndarray) -> np.ndarray:
        out = np.full(len(p), np.nan)
        if self.tree is None:
            return out
        sig = CROWN_FIELD_MM * self.mm / 2
        for i, idx in enumerate(self.tree.query_ball_point(p, 2.5 * sig)):
            if idx:
                d2 = ((self.q[idx] - p[i]) ** 2).sum(1)
                g = np.exp(-d2 / (2 * sig * sig))
                m = float((g * self.h[idx]).sum() / g.sum())
                sd = float(np.sqrt(max((g * (self.h[idx] - m) ** 2).sum() / g.sum(), 0.0)))
                out[i] = m + CROWN_UPPER_SD * sd
        return out

    def lift(self, p: np.ndarray, h_now: np.ndarray, under_mm: float, floor: float, up_y=None) -> np.ndarray:
        """How far to move points of a layer lying `under_mm` below the field (never below `floor`), blended. up_y:
        the surface normal's height (the crown is judged from straight above, so on a slope a gap along the normal
        reads 1/up_y deeper: the gap shrinks with it)."""
        H = self.H(p)
        sl = slope(up_y, len(p))
        want = np.maximum(np.where(np.isfinite(H), H - under_mm * self.mm * sl - self.clear, h_now), floor)
        return self.weight(p) * np.maximum(want - h_now, 0.0)


CAP_LIFT_SMOOTH = 8            # rounds of neighbour averaging of the cap's crown lift


def slope(up_y, n: int) -> np.ndarray:
    """How much of a gap along the scalp's normal to keep, seen from straight above (cos of the slope, 0.35 at least)."""
    if up_y is None:
        return np.ones(n)
    return np.clip(np.asarray(up_y, float), 0.35, 1.0)


def raise_cap(cap: dict, field: "CrownField | None", head: tuple, centre, k: float) -> dict:
    """Build R: the inner cap lifted under the crown's field (CROWN_UNDER_MM[1] below it) so a gap between strips there
    shows the dark cap at nearly the strips' depth. Only the cap's own layer (within 3 mm of the skin) moves."""
    if field is None or field.tree is None:
        return {**cap, "res": {**cap.get("res", {}), "crown_raised": 0}}
    mm = 0.001 / k
    q = C.MeshQuery(head[0], head[1])
    FN = C.face_normals(head[0], head[1])
    P = np.asarray(cap["P"], float)
    qp, qf, qd = q.closest(P, k=6)
    n = FN[qf]
    n = np.where(((P - np.asarray(centre, float)) * n).sum(1, keepdims=True) < 0, -n, n)
    h = ((P - qp) * n).sum(1)
    layer = qd < 3.0 * mm
    up = np.zeros(len(P))
    up[layer] = field.lift(P[layer], h[layer], CROWN_UNDER_MM[1], 0.0, up_y=n[layer][:, 1])
    # the lift smoothed over the cap's own neighbours, so the cap rises as one surface (raised vertex by vertex it read
    # as crumpled: p90 21 to 25 degrees, run 20261213-082754)
    # on the welded cap: the bake's charts split vertices along their seams, and copies smoothed apart opened a crack
    # (a 142 mm open edge over the crown, run 20261213-083537); every copy of one position moves the same
    _Pw, Fw, inv = C.weld(P, np.asarray(cap["F"]), 1e-5 * float(np.ptp(P, 0).max()), keep_all=True)
    nw = int(inv.max()) + 1
    uw = np.zeros(nw)
    np.maximum.at(uw, inv, up)
    lw = np.zeros(nw, bool)
    np.logical_or.at(lw, inv, layer)
    for _ in range(CAP_LIFT_SMOOTH):
        acc = np.zeros(nw)
        cnt = np.zeros(nw)
        for a_, b_ in ((0, 1), (1, 2), (2, 0)):
            np.add.at(acc, Fw[:, a_], uw[Fw[:, b_]])
            np.add.at(cnt, Fw[:, a_], 1)
            np.add.at(acc, Fw[:, b_], uw[Fw[:, a_]])
            np.add.at(cnt, Fw[:, b_], 1)
        nb = np.where(cnt > 0, acc / np.maximum(cnt, 1), uw)
        uw = np.where(lw, 0.5 * uw + 0.5 * nb, 0.0)
    up = uw[inv]
    # every copy moves along one normal too (the copies' own normals can differ at a seam)
    nw_ = np.zeros((nw, 3))
    np.add.at(nw_, inv, n)
    nw_ /= np.maximum(np.linalg.norm(nw_, axis=1, keepdims=True), 1e-12)
    P2 = P + nw_[inv] * up[:, None]
    return {**cap, "P": P2, "res": {**cap.get("res", {}), "crown_raised": int((up > 0.1 * mm).sum()),
                                    "crown_raised_mm_max": round(float(up.max(initial=0)) / mm, 1)}}


def make(strands: list[np.ndarray], k: float, tier: str, centre: np.ndarray, hair_rgb, rng=None, say=None, scalp=None,
         base_rgb=None, local_colour=None, edge_pts: np.ndarray | None = None) -> dict:
    """edge_pts: points on the hair's outline and hairline (the split's open edge, the scalp's edge): strips near them
    are held to half the width limit (build 3b, L3). base_rgb: the atlas's colour (the hair's lightest usual colour); local_colour(points) -> (n, 3) 0..255: the hair's
    own colour where each strip lies, written into the strip's vertex colour (multiplied by the atlas), so a strip over
    light hair is light and one over dark hair dark."""
    say = say or (lambda m: None)
    rng = rng or np.random.default_rng(11)
    mm = 0.001 / k
    keep = [s for s in strands if np.linalg.norm(np.diff(s, axis=0), axis=1).sum() > 15 * mm]
    R = np.stack([resample(s, SAMPLES) for s in keep])                     # (m, SAMPLES, 3)
    feat = R.copy()
    feat[:, 0] *= 2.0
    # C7: strands that wave together (same period and phase) cluster together: the wave's phase, scaled by its amplitude,
    # joins the shape features (a clump of waves shares its phase; averaging opposite phases flattens a wave)
    Wv = np.array([wave(s, k) for s in keep])
    amp = np.clip(Wv[:, 0], 0, 20) * mm
    ph = np.c_[np.cos(Wv[:, 2]), np.sin(Wv[:, 2])] * amp[:, None] * 6.0
    feat = np.concatenate([feat.reshape(len(R), -1), np.repeat(ph, SAMPLES // 2, 1)], 1)
    nC = min(int(round(CARDS.get(tier, 260) * AREA_SHARE)), max(4, len(keep) // 4))
    np.random.seed(int(rng.integers(1 << 30)))
    _cent, lab = kmeans2(feat, nC, minit="++", iter=25, seed=int(rng.integers(1 << 30)))
    say(f"hair.cards: {len(keep):,} strands in {nC} clusters")
    from scipy.spatial import cKDTree
    edge_tree = cKDTree(edge_pts) if edge_pts is not None and len(edge_pts) else None
    narrowed = 0
    cards = []
    for c in range(nC):
        mem = np.nonzero(lab == c)[0]
        if len(mem) == 0:
            continue
        wavy = float(np.median(Wv[mem, 0])) > WAVY_MM
        if wavy:
            # the strip follows its clump's own wave: the member nearest the clump's mean (its medoid), not the mean
            med = mem[int(np.argmin(np.linalg.norm(R[mem] - R[mem].mean(0)[None], axis=2).mean(1)))]
            spine = resample(keep[med], WAVY_SEGMENTS + 1)
        else:
            spine = resample(R[mem].mean(0), SEGMENTS + 1)
        nseg = len(spine) - 1
        T, OUT, B = strip_frame(spine, centre)
        # the members' spread across and out of the strip, at each point along it
        Rm = np.stack([resample(R[i], nseg + 1) for i in mem])             # (n, S+1, 3)
        rel = Rm - spine[None]
        across = np.abs((rel * B[None]).sum(2))
        outof = np.abs((rel * OUT[None]).sum(2))
        w = np.percentile(across, 85, axis=0) * 2 + 3 * mm
        w = np.clip(w, WIDTH_MM[0] * mm, WIDTH_MM[1] * mm)
        # the width limit (L3): narrower at the outline and hairline, the full limit only inside
        lim = np.full(len(w), MAX_WIDTH_MM.get(tier, 18.0) * mm)
        if edge_tree is not None:
            de, _ = edge_tree.query(spine)
            lim = np.where(de < EDGE_ZONE_MM * mm, lim * EDGE_WIDTH_SHARE, lim)
        narrowed += int((w > lim).any())
        w = np.minimum(w, lim)
        w = np.convolve(np.r_[w[0], w, w[-1]], [0.25, 0.5, 0.25], "valid")
        w *= np.linspace(1.0, 0.7, len(w))
        th = np.percentile(outof, 85, axis=0) * 2
        cards.append({"members": mem, "spine": spine, "T": T, "OUT": OUT, "B": B, "w": w, "wavy": wavy,
                      "crossed": bool(np.median(th / np.maximum(w, 1e-12)) > CROSS_AT)})
    crown_field = None
    if LAYERS and scalp is not None:
        # build R: (a) short strips hanging in front of the jaw are left out (a tangle of locks the generated model put
        # over the face's lower half: the wavy subject); (b) every strip lies at least STRIP_LIFT_MM over the scalp, so
        # the dark cap (1.5 mm) is under all of it and never draws the outline (the braided subject: 0.60)
        c0 = np.asarray(centre, float)
        dropped = 0
        kept_cards = []
        knots = 0
        for cd_ in cards:
            sp_ = cd_["spine"]
            ln = float(np.linalg.norm(np.diff(sp_, axis=0), axis=1).sum())
            mid = sp_[len(sp_) // 2]
            if (ln < JAW_SHORT_MM * mm and mid[1] < c0[1] - JAW_BELOW_MM * mm and mid[2] > c0[2]):
                dropped += 1
                continue
            low_ = (sp_[:, 1] < c0[1] - JAW_BELOW_MM * mm) & (sp_[:, 2] > c0[2])
            if JAW_KNOT_DEG is not None and low_.sum() >= 3:
                d_ = np.diff(sp_, axis=0)
                d_ /= np.maximum(np.linalg.norm(d_, axis=1, keepdims=True), 1e-12)
                ang = np.degrees(np.arccos(np.clip((d_[1:] * d_[:-1]).sum(1), -1, 1)))
                if float(ang[low_[1:-1]].sum()) > JAW_KNOT_DEG:
                    knots += 1
                    continue
            kept_cards.append(cd_)
        cards = kept_cards
        sq0 = C.MeshQuery(scalp[0], scalp[1])
        sN0 = C.face_normals(scalp[0], scalp[1])
        lifted = 0
        for cd_ in cards:
            q_, f_, d_ = sq0.closest(cd_["spine"], k=6)
            n_ = sN0[f_]
            n_ = np.where(((cd_["spine"] - c0) * n_).sum(1, keepdims=True) < 0, -n_, n_)
            h_ = ((cd_["spine"] - q_) * n_).sum(1)
            low = (d_ < 30 * mm) & (h_ < STRIP_LIFT_MM * mm)
            if low.any():
                cd_["spine"] = cd_["spine"] + n_ * (np.where(low, STRIP_LIFT_MM * mm - h_, 0.0))[:, None]
                lifted += 1
        # build R: over the crown, the strips to one smooth height: the field is the strips' own heights over the
        # scalp blurred over CROWN_FIELD_MM, and a strip keeps at most CROWN_SPREAD_MM of its own height about it, so
        # neighbours never stand a step apart (reads.crown_step: the shingled bands of the first subject's crown)
        smoothed, crown_moved = 0, 0.0
        # not for curls: their coils are their volume (pulled to one height the curl subject lost its outline, 0.93 to
        # 0.87, and the cap drew its back: run 20261213-080818); their crown is judged by the coil's size instead
        if CROWN_SMOOTH and cards and CURL_SPINE is None:
            sv_ = np.unique(scalp[1])
            crown_ = scalp[0][sv_][np.argmax(scalp[0][sv_][:, 1])]
            per = []
            for cd_ in cards:
                q_, f_, _d = sq0.closest(cd_["spine"], k=6)
                n_ = sN0[f_]
                n_ = np.where(((cd_["spine"] - c0) * n_).sum(1, keepdims=True) < 0, -n_, n_)
                per.append((q_, n_, ((cd_["spine"] - q_) * n_).sum(1)))
            field = CrownField(np.concatenate([a[0] for a in per]), np.concatenate([a[2] for a in per]), crown_, mm)
            for cd_, (q_, n_, h_) in zip(cards, per):
                w_ = field.weight(q_)
                if not (w_ > 0).any():
                    continue
                H_ = field.H(q_)
                ok = np.isfinite(H_) & (w_ > 0)
                sp_mm = CROWN_SPREAD_MM * mm * slope(n_[:, 1], len(n_))   # on a slope a layer reads deeper from above
                want = np.where(ok, H_ + np.clip(h_ - H_, -sp_mm, sp_mm), h_)
                want = np.maximum(want, STRIP_LIFT_MM * mm)
                if CROWN_DOWN_MAX_MM is not None:
                    want = np.maximum(want, h_ - CROWN_DOWN_MAX_MM * mm)
                dh = np.where(ok, w_ * (want - h_), 0.0)
                # moved when the strip's geometry is built, after its tile is cut from the groom's own placement: a
                # strip a few mm lower looks the same, and its rendered tiles carry over
                cd_["crown_dh"] = n_ * dh[:, None]
                # (crossed strips keep their second card: taking it off over the crown changed nothing on the first
                # subject's step and cost the wavy subject edge-on volume, 0.13 to 0.14: run 20261213-085430)
                smoothed += 1
                crown_moved = max(crown_moved, float(np.abs(dh).max()) / mm)
            crown_field = field
        say(f"hair.cards: {dropped} short strips and {knots} knotted ones in front of the jaw left out; {lifted} strips "
            f"lifted clear of the cap; {smoothed} laid to the crown's smooth height (moved at most {crown_moved:.1f} mm)")
        layers_pre = {"jaw_strips_left_out": dropped, "jaw_knots_left_out": knots, "strips_lifted_over_the_cap": lifted,
                      "strips_laid_to_the_crown": smoothed, "crown_moved_mm_max": round(crown_moved, 1)}
    else:
        layers_pre = {}
    # ---- the textures: each card's strands in its own frame
    tw, th_ = TILE
    tiles = []
    for cd in cards:
        img = Image.new("L", (tw * 2, th_ * 2), 0)
        hgt = Image.new("L", (tw * 2, th_ * 2), 128)
        dr, dh = ImageDraw.Draw(img), ImageDraw.Draw(hgt)
        sp, B, OUT, w = cd["spine"], cd["B"], cd["OUT"], cd["w"]
        guides = []                                                        # the tile's strands in its own frame
        for i in cd["members"]:
            s = resample(keep[i] if cd["wavy"] else R[i], len(sp))
            u = ((s - sp) * B).sum(1) / np.maximum(w, 1e-12) + 0.5
            z = ((s - sp) * OUT).sum(1) / np.maximum(w, 1e-12)
            v = np.linspace(0, 1, len(s))
            guides.append(np.c_[u, v, z])
            for ch in range(CHILDREN + 1):
                du = 0.0 if ch == 0 else rng.normal(0, 0.09)
                wob = 0.0 if ch == 0 else rng.normal(0, 0.02)
                uu = u + du + wob * np.sin(v * 9 + ch)
                cut = 1.0 if ch == 0 else rng.uniform(0.75, 1.0)          # children end at different lengths
                n_pts = max(2, int(len(v) * cut))
                zz = int(np.clip(128 + 100 * float(np.mean(z[:n_pts])), 0, 255))
                inside = (uu[:n_pts] > 0.02) & (uu[:n_pts] < 0.98)       # a strand past a narrowed strip's side
                run = []                                                   # is left out there, not piled on its edge
                for a_, b_, ok in zip(uu[:n_pts], v[:n_pts], inside):
                    if ok:
                        run.append((float(a_ * tw * 2), float(b_ * th_ * 2)))
                    elif run:
                        if len(run) > 1:
                            dr.line(run, fill=235 if ch == 0 else 200, width=2)
                            dh.line(run, fill=zz, width=2)
                        run = []
                if len(run) > 1:
                    dr.line(run, fill=235 if ch == 0 else 200, width=2)
                    dh.line(run, fill=zz, width=2)
        a = np.asarray(img.filter(ImageFilter.GaussianBlur(0.6)).resize((tw, th_), Image.BILINEAR), np.float64) / 255
        h = np.asarray(hgt.resize((tw, th_), Image.BILINEAR), np.float64) / 255
        # thin toward the tip: a card's end is wispy
        a *= np.linspace(1.0, 0.75, th_)[:, None]
        # feathered by strand density (L3): where few strands cross a column the cut-out fades, so a strip's sides
        # thin out instead of ending in a hard line
        dens = np.convolve(a.mean(0), np.ones(9) / 9, "same")
        a *= np.clip(dens / max(float(dens.max()), 1e-9), 0, 1)[None, :] ** FEATHER_POWER
        tiles.append({"alpha": a, "height": h, "guides": np.asarray(guides)})
    # ---- sharing: the textures clustered again on their cut-out
    nT = min(SHARED, len(tiles))
    vec = np.stack([np.asarray(Image.fromarray((t["alpha"] * 255).astype(np.uint8)).resize((16, 64)), np.float64).ravel()
                    for t in tiles]) / 255
    _c2, tlab = kmeans2(vec, nT, minit="++", iter=25, seed=int(rng.integers(1 << 30)))
    shared = []
    for g in range(nT):
        mem = np.nonzero(tlab == g)[0]
        if not len(mem):
            shared.append(None)
            continue
        cen = vec[mem].mean(0)
        best = mem[np.argmin(((vec[mem] - cen) ** 2).sum(1))]
        shared.append(int(best))
    # ---- the atlas: colour+cut-out, normal, flow (and root to tip), cap tile last
    rows = int(np.ceil((nT + 1) / ATLAS_COLS))
    W, H = tw * ATLAS_COLS, th_ * rows
    col = np.zeros((H, W, 4))
    nrm = np.zeros((H, W, 3))
    nrm[..., 2] = 1.0
    flow = np.zeros((H, W, 3))
    base = np.asarray(hair_rgb if base_rgb is None else base_rgb, float) / 255.0
    vgrad = np.linspace(0, 1, th_)[:, None]
    shade = (0.75 + 0.35 * vgrad)                                   # root darker, tip lighter

    def slot_xy(slot):
        return (slot % ATLAS_COLS) * tw, (slot // ATLAS_COLS) * th_

    for g, best in enumerate(shared):
        x0, y0 = slot_xy(g)
        if best is None:
            continue
        a, hh = tiles[best]["alpha"], tiles[best]["height"]
        noise = 1.0 + 0.12 * (rng.random((th_, tw)) - 0.5)
        rgb = np.clip(base[None, None, :] * shade[..., None] * noise[..., None], 0, 1)
        col[y0:y0 + th_, x0:x0 + tw, :3] = rgb
        col[y0:y0 + th_, x0:x0 + tw, 3] = np.clip(a * 1.6, 0, 1)
        gy, gx = np.gradient(hh * 4.0)
        n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        nrm[y0:y0 + th_, x0:x0 + tw] = n
        flow[y0:y0 + th_, x0:x0 + tw, 0] = 0.5               # the hair runs along v: (0, 1) in tile space
        flow[y0:y0 + th_, x0:x0 + tw, 1] = 1.0
        flow[y0:y0 + th_, x0:x0 + tw, 2] = np.repeat(vgrad, tw, 1)
    cap_slot = nT
    x0, y0 = slot_xy(cap_slot)
    noise = 1.0 + 0.18 * (rng.random((th_, tw)) - 0.5)
    streak = np.repeat(rng.random((1, tw)), th_, 0) * 0.2 + 0.9
    col[y0:y0 + th_, x0:x0 + tw, :3] = np.clip(base[None, None, :] * 0.85 * noise[..., None] * streak[..., None], 0, 1)
    col[y0:y0 + th_, x0:x0 + tw, 3] = 1.0
    flow[y0:y0 + th_, x0:x0 + tw] = [0.5, 1.0, 0.0]
    atlas = {"colour": Image.fromarray((col * 255).round().astype(np.uint8), "RGBA"),
             "normal": Image.fromarray(((nrm * 0.5 + 0.5) * 255).round().astype(np.uint8)),
             "flow": Image.fromarray((flow * 255).round().astype(np.uint8)), "size": [W, H], "tile": [tw, th_]}
    # ---- geometry
    P, N, T, UV, Fq, Cc = [], [], [], [], [], []
    tri_cards = 0
    pad_u = 2.0 / W

    def add_strip(spine, along, facing, across, w, slot, alpha=1.0, fade=None):
        nonlocal tri_cards
        base_i = sum(len(x) for x in P)
        x0, y0 = slot_xy(slot)
        u0, u1 = x0 / W + pad_u, (x0 + tw) / W - pad_u
        v0, v1 = y0 / H, (y0 + th_) / H
        fr0 = ROOT_FADE if fade is None else fade
        if fr0 > 0:
            # build R: the root narrows to ROOT_TAPER of the width over the fade (no blunt end; an alpha fade dithers
            # into a sandy speckle under the hashed cut-out: run 20261213-001323)
            ta0 = np.linspace(0, 1, len(spine))
            w = w * (ROOT_TAPER + (1 - ROOT_TAPER) * np.clip(ta0 / fr0, 0, 1))
        left = spine - across * (w / 2)[:, None]
        right = spine + across * (w / 2)[:, None]
        pts = np.empty((2 * len(spine), 3))
        pts[0::2], pts[1::2] = left, right
        vv = np.linspace(v0, v1, len(spine))
        uv = np.empty((2 * len(spine), 2))
        uv[0::2, 0], uv[1::2, 0] = u0, u1
        uv[0::2, 1] = uv[1::2, 1] = vv
        nn = np.repeat(facing, 2, 0)
        tt = np.repeat(along, 2, 0)
        q = []
        for i in range(len(spine) - 1):
            a, b, c, d = base_i + 2 * i, base_i + 2 * i + 1, base_i + 2 * i + 2, base_i + 2 * i + 3
            q += [[a, c, b], [b, c, d]]
        q = np.asarray(q)
        loc = q - base_i                                   # each strip's front faces the way it is turned
        geo = np.cross(pts[loc[:, 1]] - pts[loc[:, 0]], pts[loc[:, 2]] - pts[loc[:, 0]])
        flip = (geo * nn[loc[:, 0]]).sum(1) < 0
        q[flip] = q[flip][:, ::-1]
        P.append(pts)
        N.append(nn)
        T.append(np.c_[tt, np.ones(len(tt))])
        UV.append(uv)
        Fq.append(np.asarray(q))
        # build R: the root fades in (and a layer's own alpha)
        fr = ROOT_FADE if fade is None else fade
        ta = np.linspace(0, 1, len(spine))
        av = (ROOT_ALPHA + (1 - ROOT_ALPHA) * np.clip(ta / fr, 0, 1)) if fr > 0 else np.ones(len(spine))
        av = np.repeat(av * alpha, 2)
        if local_colour is not None and base_rgb is not None:
            lc = np.clip(local_colour(pts) / np.maximum(np.asarray(base_rgb, float), 1.0), 0, 1)
            Cc.append(np.c_[lc, av])
        else:
            Cc.append(np.c_[np.ones((len(pts), 3)), av])
        tri_cards += len(q)

    crossed = 0
    for ci, cd in enumerate(cards):
        slot = int(tlab[ci])
        if shared[slot] is None:
            slot = next(i for i, b in enumerate(shared) if b is not None)
        spine = cd["spine"] + cd.get("crown_dh", 0.0)
        if CURL_SPINE is not None:
            # build R, item 4: the strip's spine wound loosely round its own path, growing from the root
            r_mm, pitch_mm = CURL_SPINE
            sl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spine, axis=0), axis=1))]
            # enough points per turn to read as a coil: at 12 segments a turn had about two, a zigzag (run
            # 20261213-030725's profile)
            n_ = int(np.clip(np.ceil(sl[-1] / (pitch_mm * mm) * CURL_POINTS_PER_TURN) + 1, len(spine), 96))
            if n_ > len(spine):
                at_ = np.linspace(0, sl[-1], n_)
                lerp = lambda a: np.array([np.interp(at_, sl, a[:, j]) for j in range(a.shape[1])]).T
                spine, Tn, On, Bn = lerp(spine), lerp(cd["T"]), lerp(cd["OUT"]), lerp(cd["B"])
                unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)
                cd = {**cd, "T": unit(Tn), "OUT": unit(On), "B": unit(Bn), "w": np.interp(at_, sl, cd["w"])}
                sl = at_
            ph = rng.uniform(0, 2 * np.pi) + (1 if rng.random() < 0.5 else -1) * 2 * np.pi * sl / (pitch_mm * mm)
            rr = r_mm * mm * rng.uniform(0.7, 1.3) * np.clip(sl / (15 * mm), 0, 1)
            spine = spine + (np.cos(ph) * rr)[:, None] * cd["B"] + (np.sin(ph) * rr)[:, None] * cd["OUT"]
        add_strip(spine, cd["T"], cd["OUT"], cd["B"], cd["w"], slot)
        if cd["crossed"]:
            add_strip(spine, cd["T"], cd["B"], cd["OUT"], cd["w"] * 0.8, slot)
            crossed += 1
    layers = dict(layers_pre)
    if LAYERS and scalp is not None:
        # build R, item 3: the base, wide strips lying flat on the scalp along the flow from the roots (the crown one
        # surface), on the densest tile; and flyaways, thin strips standing a little off the outline, on the sparsest
        live = [g for g, b in enumerate(shared) if b is not None]
        dens_t = {g: float(tiles[shared[g]]["alpha"].mean()) for g in live}
        dense, sparse = max(live, key=dens_t.get), min(live, key=dens_t.get)
        sq = C.MeshQuery(scalp[0], scalp[1])
        sN = C.face_normals(scalp[0], scalp[1])
        cen0 = np.asarray(centre, float)
        roots_ = np.asarray([s_[0] for s_ in strands])
        nb = max(8, int(BASE_STRIPS * AREA_SHARE))
        if len(roots_) > nb:
            _cb, lab_b = kmeans2(roots_, nb, minit="++", iter=15, seed=int(rng.integers(1 << 30)))
            nbase = 0
            for g in range(nb):
                mem = np.nonzero(lab_b == g)[0]
                if not len(mem):
                    continue
                i0 = mem[np.argmin(np.linalg.norm(roots_[mem] - roots_[mem].mean(0), axis=1))]
                st = np.asarray(strands[i0], float)
                sl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(st, axis=0), axis=1))]
                st = st[sl <= BASE_LEN_MM * mm]
                if len(st) < 4:
                    continue
                sp_ = resample(st, SEGMENTS)
                q_, f_, d_ = sq.closest(sp_, k=6)
                nrm = sN[f_]
                nrm = np.where(((sp_ - cen0) * nrm).sum(1, keepdims=True) < 0, -nrm, nrm)
                keep_ = d_ < 20 * mm                      # only where it lies on the scalp
                if keep_.sum() < 4:
                    continue
                sp_, nrm, q_ = sp_[keep_], nrm[keep_], q_[keep_]
                sp_ = q_ + nrm * BASE_LIFT_MM * mm
                if crown_field is not None:
                    # under the crown's strips by CROWN_UNDER_MM[0], so a gap between them shows the base at their depth
                    sp_ = sp_ + nrm * crown_field.lift(q_, np.full(len(q_), BASE_LIFT_MM * mm), CROWN_UNDER_MM[0],
                                                       BASE_LIFT_MM * mm, up_y=nrm[:, 1])[:, None]
                tg = np.gradient(sp_, axis=0)
                tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-12)
                acr = np.cross(nrm, tg)
                acr /= np.maximum(np.linalg.norm(acr, axis=1, keepdims=True), 1e-12)
                wb = np.linspace(BASE_WIDTH_MM[0], BASE_WIDTH_MM[1], len(sp_)) * mm
                add_strip(sp_, tg, nrm, acr, wb, dense, alpha=1.0, fade=0.25)
                nbase += 1
            layers["base_strips"] = nbase
        # flyaways: segments of the outermost strands, pushed a little out
        far = np.asarray([np.linalg.norm(np.asarray(s_)[len(s_) // 2] - cen0) for s_ in strands])
        cand = np.argsort(-far)[:max(FLYAWAYS * 4, 1)]
        nfly = 0
        for i0 in rng.permutation(cand)[:FLYAWAYS]:
            st = np.asarray(strands[i0], float)
            if len(st) < 12:
                continue
            a0 = int(rng.integers(len(st) // 3, max(len(st) // 3 + 1, len(st) - 8)))
            seg = st[a0:a0 + int(rng.integers(16, 36))]
            if len(seg) < 4:
                continue
            seg = resample(seg, 8)
            rad = seg - cen0
            rad /= np.maximum(np.linalg.norm(rad, axis=1, keepdims=True), 1e-12)
            seg = seg + rad * np.linspace(0, rng.uniform(*FLY_OUT_MM), len(seg))[:, None] * mm
            tg = np.gradient(seg, axis=0)
            tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-12)
            acr = np.cross(rad, tg)
            acr /= np.maximum(np.linalg.norm(acr, axis=1, keepdims=True), 1e-12)
            add_strip(seg, tg, rad, acr, np.full(len(seg), FLY_WIDTH_MM * mm), sparse, alpha=FLY_ALPHA, fade=0.3)
            nfly += 1
        layers["flyaways"] = nfly
    res = {"cards": len(cards), "crossed": crossed, "strands_used": int(len(keep)), "card_triangles": int(tri_cards),
           "shared_textures": int(sum(1 for b in shared if b is not None)), "atlas": [W, H], "tile": [tw, th_],
           "width_mm": {"median": round(float(np.median([np.median(c["w"]) for c in cards])) * k * 1000, 1),
                        "max": round(float(max(np.max(c["w"]) for c in cards)) * k * 1000, 1),
                        "limit": MAX_WIDTH_MM.get(tier, 18.0), "at_the_edge": MAX_WIDTH_MM.get(tier, 18.0) * EDGE_WIDTH_SHARE},
           "strips_narrowed": narrowed,
           "waves": {"strands_amplitude_mm_median": round(float(np.median(Wv[:, 0])), 2),
                     "strands_amplitude_mm_p90": round(float(np.percentile(Wv[:, 0], 90)), 2),
                     "strips_amplitude_mm_median": round(float(np.median([wave(c["spine"], k)[0] for c in cards])), 2),
                     "wavy_strips": int(sum(c["wavy"] for c in cards)), "wavy_above_mm": WAVY_MM},
           "layers": layers, "root_fade": ROOT_FADE, "curl_spine_mm": CURL_SPINE}
    # each shared tile's own strands (u across 0..1, v root to tip 0..1, z out of the strip in widths) and its place in
    # the atlas: hair.tiles grows real hair along them (C4)
    tile_strands = [{"slot": g, "xy": slot_xy(g), "guides": tiles[b]["guides"]} for g, b in enumerate(shared)
                    if b is not None]
    live_ = [g for g, b in enumerate(shared) if b is not None]
    dense_slot = max(live_, key=lambda g: float(tiles[shared[g]]["alpha"].mean())) if live_ else 0
    return {"P": P, "N": N, "T": T, "UV": UV, "F": Fq, "C": Cc, "atlas": atlas, "cap_slot": cap_slot,
            "slot_xy": slot_xy, "res": res, "tile_strands": tile_strands, "dense_slot": dense_slot,
            "crown_field": crown_field}


def save_tile_strands(path, ts: list[dict], tile: tuple) -> None:
    """tile_strands.npz: slot, x0, y0 per strand; the strands' points (u, v, z), one after another."""
    slot, xy, pts = [], [], []
    for t in ts:
        for gd in t["guides"]:
            slot.append(t["slot"])
            xy.append(t["xy"])
            pts.append(resample(np.asarray(gd, float), WAVY_SEGMENTS + 1))      # one length for every tile
    np.savez_compressed(path, slot=np.asarray(slot, np.int32), xy=np.asarray(xy, np.int32),
                        points=np.asarray(pts, np.float32), tile=np.asarray(tile, np.int32))


def cap_mesh(Pt: np.ndarray, Fsc: np.ndarray, k: float, cap_slot: int, atlas: dict) -> dict:
    """The scalp under the hair, half a millimetre out, with the cap tile and a soft edge at the hairline."""
    mm = 0.001 / k
    used, inv = np.unique(Fsc.ravel(), return_inverse=True)
    P = Pt[used]
    F = inv.reshape(-1, 3)
    N = C.vertex_normals(P, F)
    P = P + N * CAP_OUT_MM * mm
    loops = C.boundary_loops(F)
    edge = np.concatenate(loops) if loops else np.zeros(0, np.int64)
    alpha = np.ones(len(P))
    if len(edge):
        d, _ = cKDTree(P[edge]).query(P)
        alpha = np.clip(d / (CAP_EDGE_MM * mm), 0, 1)
    W, H = atlas["size"]
    tw, th_ = atlas["tile"]
    cols = W // tw
    x0, y0 = (cap_slot % cols) * tw, (cap_slot // cols) * th_
    # the tile's texture runs along v: project the scalp from above onto it, repeated
    span = float(np.ptp(P[:, [0, 2]], 0).max())
    uu = (P[:, 0] - P[:, 0].min()) / max(span, 1e-12)
    vv = (P[:, 2] - P[:, 2].min()) / max(span, 1e-12)
    UV = np.c_[(x0 + 2 + uu * (tw - 4)) / W, (y0 + 2 + vv * (th_ - 4)) / H]
    down = np.array([0.0, -1.0, 0.0])
    Tg = down - N * (N @ down)[:, None]
    Tg /= np.maximum(np.linalg.norm(Tg, axis=1, keepdims=True), 1e-12)
    return {"P": P, "F": F, "N": N, "UV": UV, "T": np.c_[Tg, np.ones(len(P))],
            "C": np.c_[np.ones((len(P), 3)), alpha], "edge_vertices": int(len(edge))}


def thin_shell(sh: dict, k: float, head: tuple | None = None) -> dict:
    """The shell SHELL_IN_MM in, but never closer to the head's skin than 0.8 mm (thin hair lying flat)."""
    mm = 0.001 / k
    out = dict(sh)
    P = sh["P"] - sh["N"] * SHELL_IN_MM * mm
    if head is not None:
        q, f, d = C.MeshQuery(head[0], head[1]).closest(P, k=6)
        n = C.face_normals(head[0], head[1])[f]
        h = ((P - q) * n).sum(1)
        h0 = ((sh["P"] - q) * n).sum(1)
        low = (h < 0.8 * mm) & (d < 40 * mm)
        # where the shell itself is that close, the inset shrinks to keep 0.8 mm (or the shell's own height)
        P[low] = P[low] + n[low] * (np.minimum(0.8 * mm, np.maximum(h0[low], 0)) - h[low])[:, None]
    out["P"] = P
    return out


def merged(cards: dict, cap: dict | None) -> dict:
    """The strips (their faces already numbered across all strips) and the cap in one mesh."""
    P, N, T, UV, Cc = list(cards["P"]), list(cards["N"]), list(cards["T"]), list(cards["UV"]), list(cards["C"])
    F = [np.concatenate(cards["F"])]
    if cap is not None:
        F.append(cap["F"] + sum(len(p) for p in cards["P"]))
        P.append(cap["P"])
        N.append(cap["N"])
        T.append(cap["T"])
        UV.append(cap["UV"])
        Cc.append(cap["C"])
    return {"P": np.concatenate(P), "N": np.concatenate(N), "T": np.concatenate(T), "UV": np.concatenate(UV),
            "F": np.concatenate(F), "C": np.concatenate(Cc)}


def material(atlas: dict) -> dict:
    return {"name": "HairCards", "maps": {"baseColorTexture": atlas["colour"], "normalTexture": atlas["normal"]},
            "alpha": "MASK", "cutoff": 0.35, "double_sided": True, "roughness": ROUGHNESS, "anisotropy": ANISOTROPY,
            "extras": {"polysmith_hair": {"level": "cards", "engine": "alpha hash (cut-out by dithering), anisotropy along "
                                          "the vertex tangent, double sided; COLOR_0's alpha softens the cap at the hairline",
                                          "flow_map": "hair_flow.png beside the model (R, G: direction in the tile; B: root "
                                                      "to tip)"}}}


# ------------------------------------------------------------------------------------------------ build F, F2: the hairline
HAIRLINE_STEP_MM = 4.5          # one short strip every this much along the cap's edge (3.5 drew 17 layers)
HAIRLINE_LENGTH_MM = (8.0, 16.0)
HAIRLINE_WIDTH_MM = (3.0, 1.4)  # at the root, at the tip
HAIRLINE_ROWS = 4
HAIRLINE_LIFT_MM = 0.4          # over the cap
HAIRLINE_DOWN = 0.35            # how much of a strip's direction is "down the head" (the rest: out from the cap)


HAIRLINE_COVERED_MM = 5.0       # a strip is left out where the strips already lie this close over its middle (no
HAIRLINE_COVERED_N = 8          # layer more where the hair is thick at its edge: the wavy subject drew 17 layers)


# build R, R4.2: the natural hairline (a principal person's): uneven spacing, length, angle and width, the density
# rising over the first HAIRLINE_RAMP_MM behind the edge, a few fine hairs ahead of it
NATURAL = {"step_mm": 2.6, "step_jitter": (0.35, 1.8), "length_median_mm": 8.0, "length_sigma": 0.55,
           "length_mm": (2.5, 22.0), "angle_sd_deg": 22.0, "width_mm": (1.0, 2.6), "ramp_mm": 10.0, "ahead_mm": 3.0,
           "ahead_share": 0.12}


def _natural_root(rng) -> float:
    """How far behind the edge a hairline strip's root sits (mm; negative is ahead, on the skin): density rising
    linearly over the ramp, a sparse few ahead."""
    N_ = NATURAL
    if rng.uniform() < N_["ahead_share"]:
        return -rng.uniform(0, N_["ahead_mm"])
    return N_["ramp_mm"] * float(np.sqrt(rng.uniform()))     # density ~ depth: the root's depth by sqrt of uniform


def hairline_strips(cap: dict, head: tuple, k: float, atlas: dict, slot: int, rng=None, cover_P=None,
                    natural: bool = False) -> dict:
    """Build F, F2: one soft hairline for every subject. Short fine strips along the cap's edge, each grown from the edge
    out of the cap and a little down the head, lying on the skin (snapped to it, a fraction of a millimetre over the
    cap), narrowing to the tip, their colour the cap's own there and their cut-out the root end of a strand tile; the
    cap's own edge stays feathered under them. Returns a piece shaped like cap_mesh's (P, F, N, UV, T, C) and a count."""
    rng = rng or np.random.default_rng(5)
    mm = 0.001 / k
    P, F, N = cap["P"], cap["F"], cap["N"]
    loops = C.boundary_loops(F)
    if not loops:
        return {"P": np.zeros((0, 3)), "F": np.zeros((0, 3), np.int64), "N": np.zeros((0, 3)), "UV": np.zeros((0, 2)),
                "T": np.zeros((0, 4)), "C": np.zeros((0, 4)), "strips": 0}
    q = C.MeshQuery(head[0], head[1])
    FN = C.face_normals(head[0], head[1])
    tree = cKDTree(P)
    cover = cKDTree(np.asarray(cover_P, float)) if cover_P is not None and len(cover_P) else None
    left_out = 0
    W_, H_ = atlas["size"]
    tw, th_ = atlas["tile"]
    cols = W_ // tw
    x0, y0 = (slot % cols) * tw, (slot // cols) * th_
    Ps, Fs, Ns, UVs, Ts, Cs = [], [], [], [], [], []
    base = 0
    down = np.array([0.0, -1.0, 0.0])
    for lp in loops:
        pts = P[lp]
        seg = np.linalg.norm(np.diff(np.r_[pts, pts[:1]], axis=0), axis=1)
        s = np.r_[0, np.cumsum(seg)]
        if s[-1] < 4 * HAIRLINE_STEP_MM * mm:
            continue
        if natural:
            ats, at = [], 0.0
            while at < s[-1]:
                ats.append(at)
                at += NATURAL["step_mm"] * mm * rng.uniform(*NATURAL["step_jitter"])
        else:
            ats = np.arange(0, s[-1], HAIRLINE_STEP_MM * mm)
        for at in ats:
            i = int(np.searchsorted(s, at, side="right") - 1) % len(lp)
            v = lp[i]
            p0, n0 = P[v], N[v]
            # out of the cap: away from the cap's own vertices within 12 mm, in the skin's plane
            nb = tree.query_ball_point(p0, 12 * mm)
            o = p0 - P[nb].mean(0) if len(nb) > 2 else down.copy()
            o -= n0 * (o @ n0)
            o /= max(np.linalg.norm(o), 1e-12)
            dn = down - n0 * (down @ n0)
            dn /= max(np.linalg.norm(dn), 1e-12)
            d = (1 - HAIRLINE_DOWN) * o + HAIRLINE_DOWN * dn
            d /= max(np.linalg.norm(d), 1e-12)
            if natural:
                # turned in the skin's plane by a random angle; its root behind (or a little ahead of) the edge
                a_ = np.radians(rng.normal(0, NATURAL["angle_sd_deg"]))
                sd_ = np.cross(n0, d)
                d = np.cos(a_) * d + np.sin(a_) * sd_
                d /= max(np.linalg.norm(d), 1e-12)
                L = float(np.clip(rng.lognormal(np.log(NATURAL["length_median_mm"]), NATURAL["length_sigma"]),
                                  *NATURAL["length_mm"])) * mm
                back = _natural_root(rng) * mm
                p0 = p0 - o * back
                back = 0.2 * L
            else:
                L = rng.uniform(*HAIRLINE_LENGTH_MM) * mm
                back = 0.35 * L                                # its root starts under the cap's feathered edge
            t = np.linspace(0, 1, HAIRLINE_ROWS)
            spine = p0 - d * back + np.outer(t, d) * (L + back)
            sq, sf, _dd = q.closest(spine, k=6)
            sn = FN[sf]
            lift = (CAP_OUT_MM + HAIRLINE_LIFT_MM) * mm * (1.0 - 0.3 * t)
            spine = sq + sn * lift[:, None]
            if cover is not None and len(cover.query_ball_point(spine[len(spine) // 2], HAIRLINE_COVERED_MM * mm)) \
                    >= HAIRLINE_COVERED_N:
                left_out += 1
                continue
            tang = np.gradient(spine, axis=0)
            tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-12)
            side = np.cross(sn, tang)
            side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-12)
            if natural:
                w0 = rng.uniform(*NATURAL["width_mm"])
                w = (w0 + (0.45 * w0 - w0) * t) * mm
            else:
                w = (HAIRLINE_WIDTH_MM[0] + (HAIRLINE_WIDTH_MM[1] - HAIRLINE_WIDTH_MM[0]) * t) * mm
            left, right = spine - side * (w / 2)[:, None], spine + side * (w / 2)[:, None]
            Pv = np.empty((2 * HAIRLINE_ROWS, 3))
            Pv[0::2], Pv[1::2] = left, right
            u0 = rng.uniform(0.15, 0.6)
            uu = np.tile([u0, u0 + 0.25], HAIRLINE_ROWS)
            vv = np.repeat(t * 0.35, 2)
            UV = np.c_[(x0 + 2 + uu * (tw - 4)) / W_, (y0 + 2 + vv * (th_ - 4)) / H_]
            col = cap["C"][v, :3]
            alpha = np.repeat(np.clip(0.95 - 0.45 * t, 0, 1), 2)
            Ps.append(Pv)
            Ns.append(np.repeat(sn, 2, axis=0))
            Ts.append(np.c_[np.repeat(tang, 2, axis=0), np.ones(2 * HAIRLINE_ROWS)])
            UVs.append(UV)
            Cs.append(np.c_[np.tile(col, (2 * HAIRLINE_ROWS, 1)), alpha])
            for r in range(HAIRLINE_ROWS - 1):
                a, b, c2, e = base + 2 * r, base + 2 * r + 1, base + 2 * r + 2, base + 2 * r + 3
                Fs.append([a, c2, b])
                Fs.append([b, c2, e])
            base += 2 * HAIRLINE_ROWS
    if not Ps:
        return {"P": np.zeros((0, 3)), "F": np.zeros((0, 3), np.int64), "N": np.zeros((0, 3)), "UV": np.zeros((0, 2)),
                "T": np.zeros((0, 4)), "C": np.zeros((0, 4)), "strips": 0}
    return {"P": np.concatenate(Ps), "F": np.asarray(Fs, np.int64), "N": np.concatenate(Ns), "UV": np.concatenate(UVs),
            "T": np.concatenate(Ts), "C": np.concatenate(Cs), "strips": int(base // (2 * HAIRLINE_ROWS)),
            "left_out_under_strips": left_out}


def join_pieces(a: dict, b: dict) -> dict:
    """Two pieces shaped like cap_mesh's as one (b's faces renumbered after a's vertices)."""
    out = dict(a)
    for key in ("P", "N", "UV", "T", "C"):
        out[key] = np.concatenate([a[key], b[key]])
    out["F"] = np.concatenate([a["F"], b["F"] + len(a["P"])])
    return out


def overdraw_p95(cm: dict, shell_P: np.ndarray | None, head_P: np.ndarray, size: int = 384,
                 shell_F: np.ndarray | None = None) -> float:
    """Build F: the Hair set's overdraw (every strip drawn alone, the layers counted; the shell one more), estimated
    here from the six views so hair.cards can make fewer strips before the gate has to fail it. The worst view's 95th
    percentile over the hair's pixels."""
    from ..geom import cameras, raster
    from .gate_hair import VIEWS
    from .pictures import cam
    allP = np.concatenate([cm["P"], head_P] + ([shell_P] if shell_P is not None else []))
    c, r = (allP.min(0) + allP.max(0)) / 2, float(np.ptp(allP, 0).max()) * 0.56
    F = cm["F"]
    piece = C.components(len(F), C.face_adjacency(F))
    worst = 0.0
    for _name, az, el in VIEWS:
        cmr = cam(az, el, c, r, size)
        scr = cameras.project(cm["P"], cmr)
        cnt = np.zeros((size, size), np.int32)
        for b in range(int(piece.max()) + 1 if len(piece) else 0):
            fi = np.nonzero(piece == b)[0]
            if len(fi):
                _m, _d, _c, fa = raster.rasterize(scr, F[fi], size)
                cnt += (fa >= 0)
        if shell_P is not None and shell_F is not None and len(shell_F):
            _m, _d, _c, fs = raster.rasterize(cameras.project(shell_P, cmr), np.asarray(shell_F), size)
            cnt += (fs >= 0)
        hair = cnt > 0
        if hair.any():
            worst = max(worst, float(np.percentile(cnt[hair], 95)))
    return worst


# ------------------------------------------------------------------------------------------------ build R, R4.1
INNER_CAP_SHARE = 0.0           # the dark cap lies this share of the hair's height over the scalp: none, since at 40%
                                # it hid the strips' lower halves (stubs on the crown, a beanie's hard edge; run
                                # 20261212-170938): it lies under everything, the strips' own hair cap over it
INNER_CAP_MM = (1.5, 1.5)       # never lower nor higher than these over the skin: at 0.25 mm it fought the skin for
                                # depth in the engine and the scalp showed pale through it (run 20261212-181402)
INNER_CAP_BELOW_TOP_MM = 2.5    # and always at least this far under the hair's outer surface
INNER_CAP_INSET_MM = 8.0        # held back from the hairline: the strips' cap and the hairline strips fade over skin
STRIP_EDGE_SHARE_INNER = 1.0    # over the inner cap a strip near the outline keeps its width (the narrowing was for the
                                # shell's edge)
INNER_CAP_DARK = 0.6            # its colour: the hair's own times this, matt (gaps read as hair in shade)
INNER_CAP_NAME = "HairInnerCap"  # its material's name: the engine draws it matt, with no sheen


def inner_cap(Pt: np.ndarray, Fsc: np.ndarray, outer_P: np.ndarray, outer_F: np.ndarray, k: float, hair_rgb,
              say=None) -> dict:
    """Build R, R4.1: under the strips of a principal person's hair, only a dark matt cap: the scalp lifted a share of
    the hair's height (the hair's outer surface as the field's shell has it), so it lies inside the hair's volume and is
    never seen as a surface; no piece of the generated model's surface is kept. Shaped as a shell (P, F, N, UV, T,
    colour) so the stages after hair.cards treat it as one."""
    from PIL import Image
    say = say or (lambda m: None)
    mm = 0.001 / k
    loops0 = C.boundary_loops(Fsc)
    if loops0 and INNER_CAP_INSET_MM > 0:
        e0 = Pt[np.concatenate(loops0)]
        far = cKDTree(e0).query(Pt[Fsc].mean(1))[0] > INNER_CAP_INSET_MM * mm
        if far.sum() > 50:
            Fsc = Fsc[far]
    used, inv = np.unique(Fsc.ravel(), return_inverse=True)
    P = Pt[used].copy()
    F = inv.reshape(-1, 3)
    N = C.vertex_normals(P, F)
    _q, _f, d = C.MeshQuery(outer_P, outer_F).closest(P, k=6)
    if np.median(((_q - P) * N).sum(1)) < 0:       # the scalp's normals face the hair (whatever its winding)
        N = -N
    h = np.clip(INNER_CAP_SHARE * d, INNER_CAP_MM[0] * mm, INNER_CAP_MM[1] * mm)
    h = np.minimum(h, np.maximum(d - INNER_CAP_BELOW_TOP_MM * mm, INNER_CAP_MM[0] * mm))
    # smoothed over the scalp's own neighbours so the cap has no steps
    E = np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]
    for _ in range(6):
        acc = np.zeros(len(P))
        cnt = np.zeros(len(P))
        np.add.at(acc, E[:, 0], h[E[:, 1]])
        np.add.at(cnt, E[:, 0], 1)
        h = 0.5 * h + 0.5 * acc / np.maximum(cnt, 1)
    P = P + N * h[:, None]
    N2 = C.vertex_normals(P, F)
    N = np.where(((N2 * N).sum(1) < 0)[:, None], -N2, N2)
    down = np.array([0.0, -1.0, 0.0])
    Tg = down - N * (N @ down)[:, None]
    Tg /= np.maximum(np.linalg.norm(Tg, axis=1, keepdims=True), 1e-12)
    rgb = np.clip(np.asarray(hair_rgb, float) * INNER_CAP_DARK, 0, 255).astype(np.uint8)
    colour = Image.new("RGB", (8, 8), tuple(int(x) for x in rgb))
    hm = h / mm
    say(f"hair.cards: the inner cap {len(F)} triangles, {float(np.median(hm)):.1f} mm over the skin at the median "
        f"({float(hm.min()):.1f} to {float(hm.max()):.1f}), colour {rgb.tolist()}")
    return {"P": P, "F": F, "N": N, "UV": np.full((len(P), 2), 0.5), "T": np.c_[Tg, np.ones(len(P))], "colour": colour,
            "roughness": 1.0, "material_name": INNER_CAP_NAME, "anisotropy": None,
            "res": {"triangles": int(len(F)), "height_mm_median": round(float(np.median(hm)), 2),
                    "height_mm_range": [round(float(hm.min()), 2), round(float(hm.max()), 2)], "rgb": rgb.tolist()}}


def keep_solid(shell: dict, keep_pts: np.ndarray | None, k: float, near_mm: float = 6.0) -> dict | None:
    """The faces of the shell within near_mm of a marked solid structure (a braid): kept as their own piece beside the
    inner cap (a braid is a solid lock, marked so; build R's ruling). None when nothing is marked."""
    if keep_pts is None or not len(keep_pts):
        return None
    mm = 0.001 / k
    cen = shell["P"][shell["F"]].mean(1)
    near = cKDTree(np.asarray(keep_pts, float)).query(cen)[0] < near_mm * mm
    if not near.any():
        return None
    Fk = shell["F"][near]
    used, inv = np.unique(Fk.ravel(), return_inverse=True)
    return {"P": shell["P"][used], "F": inv.reshape(-1, 3), "N": shell["N"][used], "UV": shell["UV"][used],
            "T": shell["T"][used], "faces": int(near.sum())}


def with_solid(cap: dict, solid: dict | None, shell_colour) -> dict:
    """The inner cap and a kept solid piece (a braid) in one mesh, one texture: the cap's own picture on the left half,
    the shell's colour map on the right (the cap's UVs and the braid's each squeezed into their half; a flat cap's
    picture is its one colour). The material keeps the shell's sheen (the braid wants it). Unchanged cap when there is
    no solid piece."""
    from PIL import Image
    if solid is None:
        return cap
    sz = max(512, cap["colour"].size[0])
    left = cap["colour"].convert("RGB").resize((sz, sz), Image.BILINEAR)
    right = shell_colour.convert("RGB").resize((sz, sz), Image.BILINEAR)
    out = Image.new("RGB", (2 * sz, sz))
    out.paste(left, (0, 0))
    out.paste(right, (sz, 0))
    pad = 2.0 / (2 * sz)
    UVc = np.c_[np.clip(cap["UV"][:, 0], 0, 1) * (0.5 - 2 * pad) + pad, cap["UV"][:, 1]]
    UVs = np.c_[0.5 + pad + np.clip(solid["UV"][:, 0], 0, 1) * (0.5 - 2 * pad), solid["UV"][:, 1]]
    n = len(cap["P"])
    return {"P": np.r_[cap["P"], solid["P"]], "F": np.r_[cap["F"], solid["F"] + n], "N": np.r_[cap["N"], solid["N"]],
            "UV": np.r_[UVc, UVs], "T": np.r_[cap["T"], solid["T"]], "colour": out,
            "res": {**cap["res"], "solid_kept_faces": solid["faces"]}}


# ------------------------------------------------------------------------------------------------ build R: the cap baked
BAKE_SIZE = 1024                # the inner cap's own texture
BAKE_LAYER_MM = 12.0            # strand points this near the cap draw on it
BAKE_REACH_MM = 3.0             # a texel takes the nearest strand within this; past it, the base
BAKE_LINE_MM = 0.9              # the width of one drawn hair line across the flow
BAKE_BASE = 0.42                # the cap's base: the hair's colour times this (the shade under the hair)
BAKE_STRAND = (0.75, 1.15)      # each strand's own level, times the hair's colour
BAKE_LIGHT = np.array([0.3, 0.8, 0.5])


def bake_groom(cap: dict, strands: list, k: float, hair_rgb, say=None) -> dict:
    """Build R, item 1: the groom painted onto the inner cap, so a gap between strips shows hair, not a dark sheet: the
    cap gets its own texture layout (xatlas, polysmith.geom.bake.unwrap); each texel takes the nearest strand point
    within BAKE_REACH_MM of it (of the strands' parts within BAKE_LAYER_MM of the cap) and draws a hair line along that
    strand's direction there (a cosine across the flow, BAKE_LINE_MM wide, its phase the strand's own), the strand's own
    level and a little light by direction; elsewhere the base. Chart edges are padded by the nearest painted texel.
    Returns the cap with new P, F, N, UV, T, colour and what it did."""
    from PIL import Image
    from scipy import ndimage
    from ..geom import bake as BK
    say = say or (lambda m: None)
    mm = 0.001 / k
    rgb = np.asarray(hair_rgb, float)
    un = BK.unwrap(cap["P"], cap["F"], size=BAKE_SIZE, padding=4)
    idx = un["P_index"]
    P, F, UV = cap["P"][idx], un["F"], un["UV"]
    N, T = cap["N"][idx], cap["T"][idx]
    fa, W = BK.texel_map(UV, F, BAKE_SIZE)
    fa = fa.ravel()
    W = W.reshape(-1, 3)
    pix = np.nonzero(fa >= 0)[0]
    X = (W[pix, 0:1] * P[F[fa[pix], 0]] + W[pix, 1:2] * P[F[fa[pix], 1]] + W[pix, 2:3] * P[F[fa[pix], 2]])
    Nx = C.face_normals(P, F)[fa[pix]]
    # the strands' points near the cap, with their direction and their strand's number
    pts, tan, sid = [], [], []
    tree_c = cKDTree(P)
    for i, st in enumerate(strands):
        st = np.asarray(st, float)
        if len(st) < 3:
            continue
        near = tree_c.query(st)[0] < BAKE_LAYER_MM * mm
        if not near.any():
            continue
        tg = np.gradient(st, axis=0)
        pts.append(st[near])
        tan.append(tg[near])
        sid.append(np.full(int(near.sum()), i))
    out = np.zeros((BAKE_SIZE * BAKE_SIZE, 3))
    out[:] = rgb * BAKE_BASE
    painted = np.zeros(BAKE_SIZE * BAKE_SIZE, bool)
    res = {"texture": BAKE_SIZE, "charts": un["charts"], "texels": int(len(pix))}
    if pts:
        Q = np.concatenate(pts)
        Tq = np.concatenate(tan)
        Tq /= np.maximum(np.linalg.norm(Tq, axis=1, keepdims=True), 1e-12)
        S = np.concatenate(sid)
        d, j = cKDTree(Q).query(X)
        hit = d < BAKE_REACH_MM * mm
        t = Tq[j]
        t = t - Nx * (t * Nx).sum(1, keepdims=True)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
        b = np.cross(Nx, t)
        rs = np.random.default_rng(3)
        lvl = rs.uniform(*BAKE_STRAND, int(S.max()) + 1)
        ph = rs.uniform(0, 2 * np.pi, int(S.max()) + 1)
        across = ((X - Q[j]) * b).sum(1) / (BAKE_LINE_MM * mm)
        line = 0.5 + 0.5 * np.cos(2 * np.pi * across + ph[S[j]])
        lightv = BAKE_LIGHT / np.linalg.norm(BAKE_LIGHT)
        shine = 0.85 + 0.15 * np.abs(t @ lightv)
        fade = np.clip(1.0 - d / (BAKE_REACH_MM * mm), 0, 1) ** 0.5
        val = (BAKE_BASE + (lvl[S[j]] * (0.55 + 0.45 * line) * shine - BAKE_BASE) * fade)
        col = rgb[None] * val[:, None]
        out[pix[hit]] = col[hit]
        painted[pix] = True
        res.update({"strand_points": int(len(Q)), "texels_with_a_strand": round(float(hit.mean()), 3)})
    else:
        painted[pix] = True
        res.update({"strand_points": 0, "texels_with_a_strand": 0.0})
    img = out.reshape(BAKE_SIZE, BAKE_SIZE, 3)
    m = painted.reshape(BAKE_SIZE, BAKE_SIZE)
    if m.any() and not m.all():
        _dist, (iy, ix) = ndimage.distance_transform_edt(~m, return_indices=True)
        img = img[iy, ix]
    colour = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    say(f"hair.cards: the inner cap baked from the groom: {res.get('texels_with_a_strand', 0):.0%} of its texels under a "
        f"strand, {res.get('strand_points', 0):,} strand points, {un['charts']} charts")
    return {**cap, "P": P, "F": F, "N": N, "UV": UV, "T": T, "colour": colour, "res": {**cap.get("res", {}), "baked": res}}


# ------------------------------------------------------------------------------------------------ build R: the drape
DRAPE_STEP_MM = 6.0             # along the hairline at the temples (at 4, 11 mm strips lay near 3 deep)
DRAPE_LEN_MM = (30.0, 55.0)
DRAPE_WIDTH_MM = (11.0, 5.0)    # root, tip
DRAPE_LIFT_MM = 1.0             # over the skin
DRAPE_HAIR_MM = 20.0            # only where the generated model has hair this near the strip's middle (8 found 4 of 89:
                                # its locks hang 10 to 25 mm off the temple)
DRAPE_BACK = 0.45               # how much of its direction runs back (the rest down)
# the nape curtain (same piece, behind): from the hairline at the back, straight down over the nape, as long as the
# generated model has hair there, so the head's back is not seen through the hanging locks
NAPE_STEP_MM = 8.0              # 4 put 14 mm strips 3.5 deep and the overdraw to 28 (limit 22)
NAPE_LEN_MM = (90.0, 170.0)
NAPE_WIDTH_MM = (12.0, 9.0)     # a little over one layer at an 8 mm step: it covers skin, it is not body (at 14 the first
                                # try went from 22 to 30, with roots bunched on the zigzag hairline; at 9 the skin showed
                                # between them in stripes, run 20261213-030725)
NAPE_LIFT_MM = 2.0
NAPE_ROWS = 14
NAPE_BEHIND_MM = (15.0, 120.0)  # "the model has hair behind this point": within 15 mm sideways, up to 120 mm behind (a
                                # full head's nape lies 20 to 60 mm inside its hair's outer surface, so "near" missed it)


def _hair_behind(p, tree_xy, pts, side, depth) -> bool:
    """True when some of the model's hair lies behind p (-Z), within `side` sideways and `depth` back."""
    idx = tree_xy.query_ball_point(p[:2], side)
    if not idx:
        return False
    dz = p[2] - pts[idx, 2]
    return bool(((dz > -0.005 * depth / 0.12) & (dz < depth)).any())


def temple_drape(cap: dict, head: tuple, k: float, atlas: dict, slot: int, centre, target_hair: np.ndarray | None,
                 rng=None, where: str = "temple") -> dict:
    """Build R: hair that lies over the temples. From the scalp's edge beside the face (its lower front corners, either
    side), strips grow down and back over the skin, lying on it, only where the generated model has hair over that
    skin (so a bare temple in the model stays bare). Shaped like hairline_strips' piece; joined to the cap."""
    rng = rng or np.random.default_rng(9)
    mm = 0.001 / k
    empty = {"P": np.zeros((0, 3)), "F": np.zeros((0, 3), np.int64), "N": np.zeros((0, 3)), "UV": np.zeros((0, 2)),
             "T": np.zeros((0, 4)), "C": np.zeros((0, 4)), "strips": 0}
    loops = C.boundary_loops(cap["F"])
    if not loops or target_hair is None or not len(target_hair):
        return empty
    # the scalp's edge is the loop that spans the head widest, not the one with most points (a pinhole, even a zigzag
    # one through duplicate points, can have as many points and as much length)
    lp = max(loops, key=lambda l: float(np.ptp(cap["P"][l], axis=0).sum()))
    E = cap["P"][lp]
    c0 = np.asarray(centre, float)
    half_w = float(np.ptp(E[:, 0])) / 2
    nape = where == "nape"
    if nape:
        temple = E[:, 2] < E[:, 2].min() + 0.3 * np.ptp(E[:, 2])
    else:
        temple = (np.abs(E[:, 0] - c0[0]) > 0.55 * half_w) & (E[:, 1] < E[:, 1].min() + 0.5 * np.ptp(E[:, 1])) & \
                 (E[:, 2] > c0[2] - 0.2 * np.ptp(E[:, 2]))
    if temple.sum() < 3:
        return empty
    q = C.MeshQuery(head[0], head[1])
    FN = C.face_normals(head[0], head[1])
    TH = np.asarray(target_hair, float)
    th = cKDTree(TH)
    th_xy = cKDTree(TH[:, :2])
    W_, H_ = atlas["size"]
    tw, th_ = atlas["tile"]
    cols = W_ // tw
    x0, y0 = (slot % cols) * tw, (slot // cols) * th_
    Ps, Fs, Ns, UVs, Ts, Cs = [], [], [], [], [], []
    base, left_out = 0, 0
    pts = E[temple]
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    rows = NAPE_ROWS if nape else 8
    lift = (NAPE_LIFT_MM if nape else DRAPE_LIFT_MM) * mm
    widths = NAPE_WIDTH_MM if nape else DRAPE_WIDTH_MM
    order = np.argsort(np.arctan2(pts[:, 0] - c0[0], -(pts[:, 2] - c0[2]))) if nape else np.arange(len(pts))
    pts = pts[order]
    # roots at least a step apart in a straight line: the hairline zigzags (its teeth), so stepping along its length
    # put strips nearly on top of each other (90 curtain strips "8 mm apart" on one subject's nape)
    step = (NAPE_STEP_MM if nape else DRAPE_STEP_MM) * mm
    picked = []
    for i_ in range(len(pts)):
        if all(np.linalg.norm(pts[i_] - pts[j_]) >= step for j_ in picked):
            picked.append(i_)
    for i in picked:
        p0 = pts[i]
        side = np.sign(p0[0] - c0[0]) or 1.0
        d = np.array([0.0, -0.95, -0.3]) if nape else np.array([0.15 * side, -(1 - DRAPE_BACK), -DRAPE_BACK])
        d /= np.linalg.norm(d)
        L = rng.uniform(*(NAPE_LEN_MM if nape else DRAPE_LEN_MM)) * mm
        t = np.linspace(0, 1, rows)
        spine = p0 - d * 0.25 * L + np.outer(t, d) * L
        sq, sf, _dd = q.closest(spine, k=6)
        sn = FN[sf]
        sn = np.where(((sq - c0) * sn).sum(1, keepdims=True) < 0, -sn, sn)
        spine = sq + sn * lift
        if nape:
            # as long as the model has hair behind it: cut the strip at its first row with none
            near = np.array([_hair_behind(p_, th_xy, TH, NAPE_BEHIND_MM[0] * mm, NAPE_BEHIND_MM[1] * mm) for p_ in spine])
            if not near[:3].all():
                left_out += 1
                continue
            stop = int(np.argmin(near)) if not near.all() else rows
            if stop < rows:
                spine = np.array([np.interp(np.linspace(0, max(stop, 3) - 1, rows), np.arange(rows), spine[:, j])
                                  for j in range(3)]).T
                sq, sf, _dd = q.closest(spine, k=6)
                sn = FN[sf]
                sn = np.where(((sq - c0) * sn).sum(1, keepdims=True) < 0, -sn, sn)
                spine = sq + sn * lift
        elif th.query(spine[rows // 2])[0] > DRAPE_HAIR_MM * mm:
            left_out += 1
            continue
        tang = np.gradient(spine, axis=0)
        tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-12)
        acr = np.cross(sn, tang)
        acr /= np.maximum(np.linalg.norm(acr, axis=1, keepdims=True), 1e-12)
        w = (widths[0] + (widths[1] - widths[0]) * t) * mm
        Pv = np.empty((2 * rows, 3))
        Pv[0::2], Pv[1::2] = spine - acr * (w / 2)[:, None], spine + acr * (w / 2)[:, None]
        UV = np.c_[np.tile([(x0 + 2) / W_, (x0 + tw - 2) / W_], rows), np.repeat((y0 + t * (th_ - 4) + 2) / H_, 2)]
        al = np.repeat(np.clip(np.minimum(t / (0.06 if nape else 0.2), 1.0) * (1.0 - (0.3 if nape else 0.5) * t), 0, 1), 2)
        Ps.append(Pv)
        Ns.append(np.repeat(sn, 2, axis=0))
        Ts.append(np.c_[np.repeat(tang, 2, axis=0), np.ones(2 * rows)])
        UVs.append(UV)
        Cs.append(np.c_[np.tile(cap["C"][lp[temple][order][i], :3], (2 * rows, 1)), al])
        for r in range(rows - 1):
            a, b, c2, e = base + 2 * r, base + 2 * r + 1, base + 2 * r + 2, base + 2 * r + 3
            Fs.append([a, c2, b])
            Fs.append([b, c2, e])
        base += 2 * rows
    if not Ps:
        return {**empty, "left_out_where_the_model_has_no_hair": left_out}
    return {"P": np.concatenate(Ps), "F": np.asarray(Fs, np.int64), "N": np.concatenate(Ns), "UV": np.concatenate(UVs),
            "T": np.concatenate(Ts), "C": np.concatenate(Cs), "strips": int(base // (2 * rows)),
            "left_out_where_the_model_has_no_hair": left_out}

