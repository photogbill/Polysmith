"""R1, hair.split: the hair is the likeness target minus the wrapped template head (which is also the scalp).

Each face of the target is hair when its colour is not skin and it lies where hair can be:
  - outside the template's skin by more than `OUT_MM`, or
  - anywhere over the template's skull and neck (`head_neck`): hair lying flat on the head may be at or under the
    template's skull, which head.fit kept as the template's own shape under hair.
Skin colour is learnt from the target's own cheeks and forehead (on the template's narrow face), by colour and by hue
alone (ash or grey hair is as bright as shaded skin), so a painted brow, a lip or a dark eye is never hair: those lie on
the face, not outside it.

The hair is grown from the skull's own hair into neighbouring faces whose colour runs on from it; braids and ties marked on
the target are hair whatever their colour, not_hair marks never are. The labels are smoothed over neighbouring faces, small
islands of skin inside the hair are closed, and the pieces holding the skull's hair are kept (the others are reported).
"Closed": the piece's open edge, where it meets the head, is tucked
just under the template's skin, so the shell never shows a gap at the hairline; edges far from the head (hair that runs
into the shoulders of a bust) stay open and are listed.

The scalp: the template's skin vertices that have hair over them (the nearest target surface is hair), above the nape's
hairline and, on the face, above the forehead's skin. Seeds for strands
(R6) and the cap for cards (R7) come from it.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from . import common as C

OUT_MM = 1.5            # outside the template's skin by this much, and not skin-coloured: hair
TUCK_MM = 1.0           # the open edge near the head is set this far under the template's skin
NEAR_HEAD_MM = 12.0     # an open edge within this of the template's skin counts as the hairline
SCALP_CLOSE = 3        # rounds of closing on the scalp (fills holes a few vertices wide)
OPEN_MM = 20.0         # skull this far from any surface of the generated model: the model is open there
POCKET_SHARE = 0.7     # a patch that may be hair, not reached, is hair when this share of its border is hair
GROW_STEP = 30.0       # colour change (0..255, per face, smoothed) the hair may take from one face to the next
NAPE_MM = 65.0         # the nape's hairline: this far below the eyes, hair no longer grows from the head
PORTRAIT_ABOVE_EYES_MM = 20.0  # the portrait witnesses scalp only this far above the eyes and up (the cranium; a lock
                               # hanging past the cheek in the portrait is not scalp under it)
PORTRAIT_FACE_ABOVE_EYES_MM = 30.0  # build F, F2: on the face, the portrait witnesses scalp above the brows (hair swept
                                    # over a temple or a fringe on the forehead: the wavy subject's temples showed bare)
TEMPLE_MM = 48.0              # build F, F2: the temples lie this far to either side of the eyes' middle, and further
HAIRLINE_MM = 55.0     # above the eyes by this much the forehead is over: hair may lie flat there
FAR_MM = 25.0          # a target surface this far from the template's skin is not the face, whichever side it is on
BELOW_JAW_MM = 110.0   # below the eyes by this much, hair hangs past the jaw: each piece of it there is judged whole
DIM_SHARE = 0.6        # a piece there under this share of the skull hair's lightness (CIELAB L, median) and smooth
GRAIN_MIN = 2.2        # (grain under this) is not hair: clothing, a shadow; grain: the lightness's spread over 5 texels,
                       # smoothed over four rings of faces
DARKER_SHARE = 0.4     # nor one under this share of the lightness whose grain is under GRAIN_DARK (dark hanging curls
GRAIN_DARK = 2.9       # in shadow keep their grain: the wavy subject's, 0.23 of her skull hair's lightness, grain 3.2)
CHROMA_LIMIT = 5.0     # hue distance (Mahalanobis on the skin's own spread) past which a colour is not skin
SKIN_LIMIT_CROWN, CHROMA_LIMIT_CROWN = 2.5, 3.0   # the same over the skull, where hair is expected
# build F, F1: the cranium under a full head of hair is hair, whatever colour the generated model painted it
CRANIUM_ABOVE_EYES_MM = 20.0   # the cranium: template skin this far above the eyes and up, where hair grows (not the
                               # forehead below HAIRLINE_MM, not the ears)
CRANIUM_FULL_SHARE = 0.5       # a full head of hair: this share of the cranium the portrait sees is under its hair
CRANIUM_OUTER_MM = 3.0         # and only the outermost surface over each template vertex, within this
CRANIUM_REACH_MM = 60.0        # target surface up to this far out from the cranium is the hair's (not a hanging lock)
SKIN_AT_MM = 15.0       # build Q: the skin's colour is read this near the target's own cheek and forehead points
SKIN_AT = (50, 280, 205, 425, 151, 108, 337)     # ... these (MediaPipe's numbering): cheeks, and the forehead's middle
SKIN_LIMIT = 4.0        # colour distance (Mahalanobis, as head.fit's) past which a colour is not skin


def skin_model(cols: np.ndarray):
    c = np.asarray(cols, float)
    mu = np.median(c, 0)
    d = c - mu
    keep = np.linalg.norm(d, axis=1) < np.percentile(np.linalg.norm(d, axis=1), 80)
    c = c[keep]
    mu = c.mean(0)
    cov = np.cov(c.T) + np.eye(3) * 60.0
    return mu, np.linalg.inv(cov)


def colour_distance(col: np.ndarray, model) -> np.ndarray:
    mu, icov = model
    d = col - mu
    return np.sqrt(np.einsum("ij,jk,ik->i", d, icov, d))


def face_grain(S: dict, adj: np.ndarray, rounds: int = 4) -> np.ndarray:
    """Each target face's texture grain: the lightness's spread over 5 x 5 texels of its texture at the face's middle,
    smoothed over `rounds` rings of faces (build 3c)."""
    from scipy import ndimage
    P, F, UV, fm = S["P"], S["F"], S["UV"], S["face_material"]
    g = np.zeros(len(F))
    for i, tx in enumerate(S["textures"]):
        if tx is None:
            continue
        L = np.asarray(tx.convert("L"), np.float64)
        gm = np.sqrt(np.maximum(ndimage.uniform_filter(L ** 2, 5) - ndimage.uniform_filter(L, 5) ** 2, 0))
        sel = fm == i
        uv = UV[F[sel]].mean(1)
        h, w = gm.shape
        g[sel] = gm[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]
    for _ in range(rounds):
        acc = g.copy()
        cnt = np.ones(len(F))
        np.add.at(acc, adj[:, 0], g[adj[:, 1]])
        np.add.at(acc, adj[:, 1], g[adj[:, 0]])
        np.add.at(cnt, adj[:, 0], 1)
        np.add.at(cnt, adj[:, 1], 1)
        g = acc / cnt
    return g


def cranium_hair(S: dict, pw: dict | None, say=None) -> tuple[np.ndarray | None, dict]:
    """Build F, F1: the template vertices on which hair surely grows. A standard hairline on the template (the cranium:
    above the eyes by CRANIUM_ABOVE_EYES_MM, on the face only above the forehead's skin, above the nape) is all scalp
    when the portrait shows a full head of hair (CRANIUM_FULL_SHARE of the cranium it sees is under its hair); the
    portrait then only takes scalp away, where it looks straight at the head inside the face's own landmarks and sees
    no hair there (a high forehead, a receding line). Colour never adds or removes it: the generated model can paint a
    whole side of the crown in skin-like highlights (the wavy subject), seen by the portrait only at a grazing angle.
    Returns (bool per template vertex or None, numbers)."""
    say = say or (lambda m: None)
    t, Pt, k = S["t"], S["Pt"], S["k"]
    mm = 0.001 / k
    if pw is None or pw.get("visible") is None:
        return None, {"used": False, "why": "no portrait or landmarks"}
    Fs = t["F"][S["skin_faces"]]
    skin_v = np.unique(Fs.ravel())
    ey = (S["eyes"][0][1] + S["eyes"][1][1]) / 2
    vy = Pt[:, 1]
    on_face = np.zeros(len(Pt), bool)
    on_face[t["parts"]["narrow_face"]] = True
    cr = np.zeros(len(Pt), bool)
    cr[skin_v] = True
    cr &= (vy > ey + CRANIUM_ABOVE_EYES_MM * mm) & ~(on_face & (vy < ey + HAIRLINE_MM * mm))
    vis = pw["visible"] & cr
    share = float((pw["seen_raw"] & vis).sum()) / max(int(vis.sum()), 1)
    info = {"cranium_vertices": int(cr.sum()), "seen_by_portrait": int(vis.sum()),
            "under_its_hair_share": round(share, 3)}
    if vis.sum() < 50 or share < CRANIUM_FULL_SHARE:
        info.update({"used": False, "why": f"the portrait does not show a full head of hair over the cranium "
                                           f"({share:.2f} < {CRANIUM_FULL_SHARE})"})
        return None, info
    bare = pw["in_face"] & pw["visible"] & ~pw["seen_raw"] & cr
    out = cr & ~bare
    info.update({"used": True, "removed_where_the_portrait_sees_skin": int(bare.sum()), "vertices": int(out.sum())})
    say(f"hair.split: a full head of hair ({share:.2f} of the cranium the portrait sees); {int(out.sum()):,} cranium "
        f"vertices are scalp whatever the model's colour ({int(bare.sum())} left bare where the portrait sees skin)")
    return out, info


def even_scalp(scalp: np.ndarray, twins: np.ndarray, may: np.ndarray) -> np.ndarray:
    """Build Q2: the scalp made the same on both sides. Where a point is scalp and its mirror twin on the template is
    not, the twin is scalp too, if hair may grow there (`may`). A generated model with its hair swept back on one side
    left a bare notch in the hairline over that temple; the cap and the hairline's short strips follow the scalp, so
    they then cover both temples alike. Returns the points added."""
    has = (twins >= 0) & scalp
    add = np.zeros(len(scalp), bool)
    add[twins[has]] = True
    return add & may & ~scalp


def split(S: dict, say=None, forced: np.ndarray | None = None, banned: np.ndarray | None = None,
          portrait_hair: np.ndarray | None = None, cranium: np.ndarray | None = None,
          skin_at: np.ndarray | None = None, temples: str = "as_made") -> dict:
    """forced: target faces that are hair whatever their colour (a braid or tie marked on the target itself);
    banned: target faces that are never hair (a not_hair mark: clothing, a strap); portrait_hair: template vertices the
    portrait shows hair over (portrait.scalp_seen): scalp too, above the eyes by PORTRAIT_ABOVE_EYES_MM; cranium:
    template vertices hair surely grows on (cranium_hair): the target's faces over them are hair whatever their colour,
    and those read as skin are listed to be repainted with the hair's own colour ("repaint_faces")."""
    say = say or (lambda m: None)
    P, F, fcol, k = S["P"], S["F"], S["fcol"], S["k"]
    t, Pt = S["t"], S["Pt"]
    mm = 0.001 / k                                   # one millimetre in target units
    sf = S["skin_faces"]
    Fs = t["F"][sf]
    Cf = P[F].mean(1)
    # signed distance of each target face's middle to the template's skin
    q, fi, dist = C.closest_on_mesh(Pt, Fs, Cf, k=10)
    Ns = C.face_normals(Pt, Fs)
    sgn = np.sign(((Cf - q) * Ns[fi]).sum(1))
    sd = sgn * dist
    # which template part each target face lies over
    near_v = Fs[fi, 0]
    over_skull = np.isin(near_v, t["parts"]["head_neck"])
    over_narrow = np.isin(near_v, t["parts"]["narrow_face"])
    # skin colour from the target's cheeks and forehead (on the template's narrow face, close to it): never the brows,
    # eyes, lips or glasses, whose colours would pull the skin's mean dark
    eye_c = (S["eyes"][0] + S["eyes"][1]) / 2
    rel = (Cf - eye_c) * k                                # metres from between the eyes
    cheeks = (rel[:, 1] < -0.015) & (rel[:, 1] > -0.04) & (np.abs(rel[:, 0]) > 0.022) & (np.abs(rel[:, 0]) < 0.05)
    forehead = (rel[:, 1] > 0.03) & (rel[:, 1] < 0.05) & (np.abs(rel[:, 0]) < 0.02)
    samp = over_narrow & (np.abs(sd) < 3 * mm) & (cheeks | forehead)
    if samp.sum() < 60:
        samp = over_narrow & (np.abs(sd) < 2.5 * mm)
    if samp.sum() < 60:
        raise C.HairError(f"only {int(samp.sum())} target faces lie on the template's face: is head.fit's fit good?")
    skin_from = "the target's faces on the template's cheeks and forehead"
    if skin_at is not None and len(skin_at) >= 3:
        # build Q, Q4.2: the skin's colour read where the target's own face points say its cheeks and forehead are.
        # A head fitted to its portrait no longer lies on the generated model (the face is moved to the portrait's
        # proportions, 12 mm in the median on the first subject): "the target's faces on the template's cheeks" were
        # then hair and shadow, the skin was learnt dark ([98, 65, 67]), dark hair read as skin and the split
        # stopped at the jaw: a bob cut from long hair
        from scipy.spatial import cKDTree
        d_at, _ = cKDTree(np.asarray(skin_at, float)).query(Cf)
        own = d_at < SKIN_AT_MM * mm
        if own.sum() >= 60:
            samp = own
            skin_from = "the target's faces at its own cheek and forehead points"
    model = skin_model(fcol[samp])
    cd = colour_distance(fcol, model)
    dark = fcol.mean(1) < 0.45 * model[0].mean()
    # also by hue alone (the colour with its brightness taken out): ash and grey hair are as bright as shaded skin
    chroma = fcol / np.maximum(fcol.sum(1, keepdims=True), 1e-6)
    cs = chroma[samp][:, :2]
    cmu = np.median(cs, 0)
    ccov = np.cov(cs.T) + np.eye(2) * 1e-5
    dc = chroma[:, :2] - cmu
    chroma_d = np.sqrt(np.einsum("ij,jk,ik->i", dc, np.linalg.inv(ccov), dc))
    # (darkness alone is not enough: skin in a hair's shadow is dark too, but keeps skin's hue)
    not_skin = (cd > SKIN_LIMIT) | (chroma_d > CHROMA_LIMIT) | (dark & (chroma_d > 0.5 * CHROMA_LIMIT))
    # over the skull above the eyes, and above the forehead's skin, hair is what is expected: there only a colour close to the skin's is skin (a bald
    # scalp or a high forehead), so ash and grey hair near the skin's hue still count
    eye_y0 = (S["eyes"][0][1] + S["eyes"][1][1]) / 2
    high = Cf[:, 1] > eye_y0 + HAIRLINE_MM * mm        # above the highest a forehead's skin reaches
    crown = (over_skull & (Cf[:, 1] > eye_y0)) | high
    not_skin |= crown & ((cd > SKIN_LIMIT_CROWN) | (chroma_d > CHROMA_LIMIT_CROWN))
    if forced is not None and len(forced):
        not_skin[forced] = True
    # build F, F1: over the cranium under a full head of hair, the generated model's own surface is the hair's
    forced_c = np.zeros(len(F), bool)
    if cranium is not None:
        forced_c = over_skull & cranium[near_v] & (sd > -6 * mm) & (dist < CRANIUM_REACH_MM * mm)
        # only the outermost surface there: a generated head can hold its own bald scalp under its hair, and that
        # inner layer forced to hair doubled the strips (the first subject: 11 layers to 17)
        top = np.full(len(Pt), -np.inf)
        np.maximum.at(top, near_v, np.where(dist < CRANIUM_REACH_MM * mm, sd, -np.inf))
        forced_c &= sd >= top[near_v] - CRANIUM_OUTER_MM * mm
        if banned is not None and len(banned):
            forced_c[banned] = False
    repaint = forced_c & ~not_skin
    not_skin |= forced_c
    # where hair may be: outside the head (in front of its skin, or far from it whatever the side: a bust's hair below
    # the neck lies beyond the template's open neck, where the nearest skin's normal says little), or over the skull
    outside = (sd > OUT_MM * mm) | (dist > FAR_MM * mm)
    eligible = outside | (over_skull & (sd > -6 * mm))
    over_face = np.isin(near_v, t["parts"]["face"])
    # brows, lids, lips, makeup: on the face, never hair; above the forehead's skin, hair swept flat on the head is
    # within a few millimetres of the template, so there only the colour decides
    eligible &= ~(over_narrow & (sd < 4 * mm) & ~high)
    eligible &= ~(over_face & (sd < 2.5 * mm) & (dist < FAR_MM * mm) & ~high)
    eye_y = eye_c[1]
    brow_band = (Cf[:, 1] > eye_y - 10 * mm) & (Cf[:, 1] < eye_y + 40 * mm)
    eligible &= ~(over_face & brow_band & (sd < 6 * mm))  # painted brows sit a few millimetres proud of the brow ridge
    # the bust's own cut (its flat underside) is never hair, whatever its colour
    Nf_t = C.face_normals(P, F)
    lo_y, span_y = float(P[:, 1].min()), float(np.ptp(P[:, 1]))
    eligible &= ~((Cf[:, 1] < lo_y + 0.015 * span_y) & (np.abs(Nf_t[:, 1]) > 0.7))
    cand = (eligible & not_skin) | forced_c
    # topology on welded positions: a .glb splits a vertex wherever its texture coordinate changes
    _Pw, Fw, winv = C.weld(P, F, 1e-7 * float(np.ptp(P, 0).max()), keep_all=True)
    adj = C.face_adjacency(Fw)
    # grown from the hair on the skull: a neighbouring face joins when it may be hair and its colour runs on from the
    # hair beside it (clothing, a strap or a shadow on the shoulders meets the hair with a jump in colour)
    fsm = fcol.copy()
    for _ in range(2):
        acc = fsm.copy()
        cnt = np.ones(len(F))
        np.add.at(acc, adj[:, 0], fsm[adj[:, 1]])
        np.add.at(acc, adj[:, 1], fsm[adj[:, 0]])
        np.add.at(cnt, adj[:, 0], 1)
        np.add.at(cnt, adj[:, 1], 1)
        fsm = acc / cnt[:, None]
    if forced is not None and len(forced):
        cand[forced] = True
    if banned is not None and len(banned):
        cand[banned] = False
    seed = cand & over_skull & (Cf[:, 1] > eye_y)
    seed |= forced_c
    if forced is not None and len(forced):
        seed[forced] = True
    if seed.sum() < 50:
        raise C.HairError(f"only {int(seed.sum())} faces over the skull read as hair: is the skin colour right "
                          f"(learnt {np.round(model[0]).astype(int).tolist()})?")
    hair = seed.copy()
    step = np.linalg.norm(fsm[adj[:, 0]] - fsm[adj[:, 1]], axis=1) < GROW_STEP
    grown = 0
    for _ in range(4000):
        a_in, b_in = hair[adj[:, 0]], hair[adj[:, 1]]
        add = np.r_[adj[:, 1][a_in & ~b_in & step & cand[adj[:, 1]]], adj[:, 0][b_in & ~a_in & step & cand[adj[:, 0]]]]
        if not len(add):
            break
        hair[add] = True
        grown += len(np.unique(add))
    # pockets: hair-coloured patches the growth could not step into (a black lock beside a lit brown one changes colour
    # by more than a step) but which the hair mostly surrounds are hair too
    pockets = 0
    lo = np.nonzero(cand & ~hair)[0]
    if len(lo):
        loc = -np.ones(len(F), np.int64)
        loc[lo] = np.arange(len(lo))
        pa = adj[(loc[adj[:, 0]] >= 0) & (loc[adj[:, 1]] >= 0)]
        comp = C.components(len(lo), loc[pa])
        inside = np.zeros(len(F), bool)
        for cid in np.unique(comp):
            fs = lo[comp == cid]
            inside[:] = False
            inside[fs] = True
            e = adj[inside[adj[:, 0]] ^ inside[adj[:, 1]]]
            if not len(e):
                continue
            other = np.where(inside[e[:, 0]], e[:, 1], e[:, 0])
            if hair[other].mean() >= POCKET_SHARE:
                hair[fs] = True
                pockets += len(fs)
    sk_up = over_skull & (Cf[:, 1] > eye_y)
    left_out = cand & ~hair                            # reported: could be hair, never reached from the skull
    # smooth the labels over neighbouring faces (three rounds of a majority with the face itself)
    lab = hair.astype(float)
    for _ in range(3):
        s = lab.copy()
        c = np.ones(len(F))
        np.add.at(s, adj[:, 0], lab[adj[:, 1]])
        np.add.at(s, adj[:, 1], lab[adj[:, 0]])
        np.add.at(c, adj[:, 0], 1)
        np.add.at(c, adj[:, 1], 1)
        lab = (s / c > 0.5).astype(float)
    hair = lab > 0.5
    hair |= forced_c
    if forced is not None and len(forced):
        hair[forced] = True
    if banned is not None and len(banned):
        hair[banned] = False
    # close small islands of non-hair inside the hair
    A = C.face_areas(P, F)
    non = np.nonzero(~hair)[0]
    loc = -np.ones(len(F), np.int64)
    loc[non] = np.arange(len(non))
    pa = adj[(loc[adj[:, 0]] >= 0) & (loc[adj[:, 1]] >= 0)]
    comp = C.components(len(non), loc[pa])
    hair_area = float(A[hair].sum())
    closed = 0
    for cid in np.unique(comp):
        fs = non[comp == cid]
        if A[fs].sum() < 0.01 * hair_area:
            # an island only if every neighbour outside it is hair
            inside = np.zeros(len(F), bool)
            inside[fs] = True
            e = adj[inside[adj[:, 0]] ^ inside[adj[:, 1]]]
            other = np.where(inside[e[:, 0]], e[:, 1], e[:, 0])
            if len(other) and hair[other].all():
                hair[fs] = True
                closed += len(fs)
    # below the jaw (build 3c): hair hangs there in locks; dark clothing, or a shadow, that the growth reached through the
    # collar's gradient is a piece of its own once cut at the jaw's height, darker than the skull's hair or dark and
    # smooth (hair has grain: strands vary its lightness within a few texels; cloth and shadow do not)
    jaw_left_out = []
    yy = (Cf[:, 1] - eye_y) / mm
    below = np.nonzero(hair & (yy < -BELOW_JAW_MM))[0]
    if len(below) and not (forced is not None and len(forced) and np.isin(below, forced).all()):
        from .portrait import lab as _lab
        Lf = _lab(fcol)[:, 0]
        gs = face_grain(S, adj)
        seed_L = float(np.median(Lf[seed & hair])) if (seed & hair).any() else float(np.median(Lf[hair]))
        locb = -np.ones(len(F), np.int64)
        locb[below] = np.arange(len(below))
        pb = adj[(locb[adj[:, 0]] >= 0) & (locb[adj[:, 1]] >= 0)]
        compb = C.components(len(below), locb[pb])
        for cid in np.unique(compb):
            fs = below[compb == cid]
            if forced is not None and len(forced) and np.isin(fs, forced).any():
                continue                                  # a marked braid or tie stays
            Lm, gm = float(np.median(Lf[fs])), float(np.median(gs[fs]))
            if (Lm < DIM_SHARE * seed_L and gm < GRAIN_MIN) or (Lm < DARKER_SHARE * seed_L and gm < GRAIN_DARK):
                hair[fs] = False
                jaw_left_out.append({"faces": int(len(fs)), "area_cm2": round(float(A[fs].sum()) * (k * 100) ** 2, 1),
                                     "lightness": round(Lm, 1), "grain": round(gm, 2),
                                     "skull_hair_lightness": round(seed_L, 1)})
        if jaw_left_out:
            say(f"hair.split: {len(jaw_left_out)} piece(s) below the jaw left out as not hair (darker or smoother than "
                f"the skull's hair)")
    # the pieces that hold the skull's hair (or a marked braid or tie): a hair-coloured piece elsewhere is not hair
    hf = np.nonzero(hair)[0]
    loc = -np.ones(len(F), np.int64)
    loc[hf] = np.arange(len(hf))
    pa = adj[(loc[adj[:, 0]] >= 0) & (loc[adj[:, 1]] >= 0)]
    comp = C.components(len(hf), loc[pa])
    areas = np.bincount(comp, weights=A[hf])
    from_head = np.zeros(len(areas), bool)
    from_head[np.unique(comp[seed[hf]])] = True
    if forced is not None and len(forced):
        fl = loc[forced]
        from_head[np.unique(comp[fl[fl >= 0]])] = True
    if not from_head.any():
        from_head[int(np.argmax(areas))] = True
    # a piece holding the skull's hair counts when it is at least 2% of the largest such piece (a stray seed is not)
    big_area = float(areas[from_head].max())
    keep_c = np.nonzero(from_head & (areas >= 0.02 * big_area))[0]
    keep_f = hf[np.isin(comp, keep_c)]
    others = sorted([float(a) for i, a in enumerate(areas) if i not in set(keep_c.tolist())], reverse=True)
    say(f"hair.split: {len(keep_f):,} faces kept of {len(hf):,} hair-coloured; {len(others)} other piece(s)")
    # the hair piece on its own vertices
    used, inv = np.unique(F[keep_f].ravel(), return_inverse=True)
    Ph = P[used].copy()
    Fh = inv.reshape(-1, 3)
    UVh = S["UV"][used]
    # its open edges: near the head they are tucked under the template's skin
    wid = winv[used]                                  # each kept vertex's welded id
    wu, wF = np.unique(wid, return_inverse=True)
    Fhw = wF[Fh]                                      # the piece on welded vertices
    loops = C.boundary_loops(Fhw)
    Pw_h = np.zeros((len(wu), 3))
    Pw_h[wF] = Ph
    qv, fv, dv = C.closest_on_mesh(Pt, Fs, Pw_h, k=10)
    Nv = Ns[fv]
    tucked = 0
    loop_info = []
    newpos = Pw_h.copy()
    for lp in loops:
        near = dv[lp] < NEAR_HEAD_MM * mm
        newpos[lp[near]] = qv[lp[near]] - Nv[lp[near]] * TUCK_MM * mm
        tucked += int(near.sum())
        L = float(np.linalg.norm(np.diff(Pw_h[np.r_[lp, lp[:1]]], axis=0), axis=1).sum()) * k
        loop_info.append({"vertices": int(len(lp)), "length_m": round(L, 3), "at_head": round(float(near.mean()), 3)})
    Ph = newpos[wF]
    loop_info.sort(key=lambda x: -x["length_m"])
    # the scalp: template skin vertices whose nearest target surface is hair
    skin_v = np.unique(Fs.ravel())
    _, tf, td = C.closest_on_mesh(P, F, Pt[skin_v], k=10)
    in_piece = np.zeros(len(F), bool)
    in_piece[keep_f] = True
    ey = eye_c[1]
    vy = Pt[skin_v, 1]
    on_face = np.isin(skin_v, t["parts"]["narrow_face"])
    # hair grows from the head above the nape's hairline, and on the face only above the forehead's skin: the neck under
    # hanging hair, the eyes behind glasses or a lock lying on the cheek are not scalp
    grows = (vy > ey - NAPE_MM * mm) & ~(on_face & (vy < ey + HAIRLINE_MM * mm))
    # where the generated model has no surface at all near the skull (a model made from a front portrait can be open
    # at the back), hair is assumed: that skull is scalp too, and the cap covers it
    open_here = grows & (td > OPEN_MM * mm)
    by_portrait = np.zeros(len(skin_v), bool)
    if portrait_hair is not None:
        face_ok = on_face & (vy > ey + PORTRAIT_FACE_ABOVE_EYES_MM * mm)
        # and beside the eyes, past the brows' ends: the temples (hair swept over them comes down to eye level)
        cx = (S["eyes"][0][0] + S["eyes"][1][0]) / 2
        temple = (vy > ey + 5 * mm) & (np.abs(Pt[skin_v, 0] - cx) > TEMPLE_MM * mm)
        by_portrait = ((grows | face_ok) & (vy > ey + PORTRAIT_ABOVE_EYES_MM * mm)) | temple
        by_portrait &= portrait_hair[skin_v]
    from_target = (in_piece[tf] & (td < 60 * mm) & grows) | open_here
    if cranium is not None:
        by_portrait |= grows & cranium[skin_v]
    portrait_added = int((by_portrait & ~from_target).sum())
    scalp_v = skin_v[from_target | by_portrait]
    scalp = np.zeros(len(Pt), bool)
    scalp[scalp_v] = True
    # the scalp closed: small holes in it (a dark lock the split left out lies over them) are filled, so the cap over it
    # is whole and fades only at its true edge (three rounds out, three back, only where hair grows)
    may = np.zeros(len(Pt), bool)
    may[skin_v[grows]] = True
    ea = np.r_[Fs[:, [0, 1]], Fs[:, [1, 2]], Fs[:, [2, 0]]]
    before = int(scalp.sum())
    cl = scalp.copy()
    for _ in range(SCALP_CLOSE):
        g = cl.copy()
        g[ea[:, 0][cl[ea[:, 1]]]] = True
        g[ea[:, 1][cl[ea[:, 0]]]] = True
        cl = g & may
    for _ in range(SCALP_CLOSE):
        g = cl.copy()
        g[ea[:, 0][~cl[ea[:, 1]]]] = False
        g[ea[:, 1][~cl[ea[:, 0]]]] = False
        cl = g
    scalp |= cl
    scalp_holes_filled = int(scalp.sum()) - before
    scalp_evened = 0
    if temples == "even":
        from ..head import shapes as head_shapes
        add = even_scalp(scalp, head_shapes.mirror_twins(t), may)
        scalp |= add
        scalp_evened = int(add.sum())
        if say:
            say(f"hair.split: the scalp made the same on both sides: {scalp_evened} points added (temples: even)")
    scalp_v = np.nonzero(scalp)[0]
    scalp_faces = sf[scalp[Fs].all(1)]
    # how thick the hair is over the scalp (hair surface to scalp), in metres
    _, _, thick = C.closest_on_mesh(Ph, Fh, Pt[scalp_v], k=10) if len(scalp_v) else (None, None, np.zeros(0))
    hair_col = np.median(fcol[keep_f], 0)
    res = {"faces": int(len(keep_f)), "faces_hair_coloured": int(len(hf)), "other_pieces": len(others),
           "other_pieces_area_share": round(sum(others) / max(float(areas.sum()), 1e-12), 4),
           "islands_closed_faces": int(closed), "pocket_faces": int(pockets), "below_jaw_left_out": jaw_left_out,
           "over_skull_left_as_not_hair": {"not_eligible": int((sk_up & ~hair & ~eligible).sum()),
                                           "read_as_skin": int((sk_up & ~hair & eligible & ~not_skin).sum()),
                                           "hair_coloured_not_kept": int((sk_up & ~hair & cand).sum()),
                                           "dark_read_as_skin": int((sk_up & ~hair & eligible & ~not_skin & dark).sum())}, "seed_faces": int(seed.sum()),
           "faces_marked_as_hair": int(len(forced)) if forced is not None else 0,
           "faces_marked_not_hair": int(len(banned)) if banned is not None else 0, "pieces_kept": int(len(keep_c)),
           "may_be_hair_but_not_reached": int(left_out.sum()), "open_edges": loop_info[:8], "open_loops": len(loops),
           "edge_vertices_tucked": tucked, "scalp_vertices": int(len(scalp_v)), "scalp_vertices_where_the_model_is_open": int(open_here.sum()),
           "scalp_holes_filled_vertices": scalp_holes_filled, "scalp_vertices_evened": scalp_evened, "scalp_vertices_added_by_portrait": portrait_added, "scalp_faces": int(len(scalp_faces)),
           "hair_colour_rgb": [int(round(x)) for x in hair_col], "skin_colour_rgb": [int(round(x)) for x in model[0]],
           "area_m2": round(float(C.face_areas(Ph, Fh).sum()) * k * k, 4),
           "thickness_over_scalp_mm": {"median": round(float(np.median(thick)) * k * 1000, 1) if len(thick) else None,
                                       "p90": round(float(np.percentile(thick, 90)) * k * 1000, 1) if len(thick) else None},
           "metres_per_unit": round(k, 6)}
    kept = np.zeros(len(F), bool)
    kept[keep_f] = True
    res["cranium_faces_forced"] = int((forced_c & kept).sum())
    res["cranium_faces_repainted"] = int((repaint & kept).sum())
    return {"P": Ph, "F": Fh, "UV": UVh, "src_faces": keep_f, "src_vertices": used, "scalp": scalp,
            "scalp_faces": scalp_faces, "hair_colour": hair_col, "label_all": hair, "res": res,
            "repaint_faces": np.nonzero(repaint & kept)[0]}


def repaint(tex, UV: np.ndarray, F: np.ndarray, faces: np.ndarray, hair_faces: np.ndarray):
    """Build F, F1: the texels of `faces` (target faces forced to hair whose painted colour reads as skin) given the
    colour of the nearest texel of the hair's own faces, so the hair keeps its grain and no skin-coloured patch or
    stripe is carried onto the shell, the strips or the cap. Returns (picture, texels repainted)."""
    from PIL import Image
    from scipy.ndimage import distance_transform_edt
    from ..geom.bake import texel_map
    im = tex.convert("RGB")
    W0, H0 = im.size
    size = max(W0, H0)
    if (W0, H0) != (size, size):
        im = im.resize((size, size), Image.BILINEAR)
    face_at, _w = texel_map(UV, F, size)
    bad = np.isin(face_at, faces)
    good = np.isin(face_at, np.setdiff1d(hair_faces, faces))
    if not bad.any() or not good.any():
        return tex, 0
    arr = np.asarray(im).copy()
    _d, (iy, ix) = distance_transform_edt(~good, return_indices=True)
    arr[bad] = arr[iy[bad], ix[bad]]
    out = Image.fromarray(arr)
    if (W0, H0) != (size, size):
        out = out.resize((W0, H0), Image.BILINEAR)
    return out, int(bad.sum())
