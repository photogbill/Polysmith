"""Build R, R0 (the Performance set): the mouth judged from the engine's front stills at the marks.

    from polysmith.perform import look_perform as lp
    lp.mouth(still)              -> {"open", "opening_w", "jaw_off", "teeth_row", "teeth_runs", ...}
    lp.judge(stills, limits)     -> {"rows", "fails"}: every fail by name and mark

The set's camera looks straight at the face's centre, so the picture's middle column is the face's middle (or give
`midline`). The mouth's opening is the largest dark region (CIELAB L under 32) in the lower face near the middle.

- **The jaw leaves the middle**: the opening's centre against the face's middle, as a share of the opening's width,
  and the opening's wedge (its top edge's tilt against its bottom edge's, in degrees: an open jaw pulled to one side
  opens wider on that side). Either over its limit fails by name, on any mark where the mouth is open.
- **The teeth show as a row**: measured and said, not judged. In each column of the opening, the band just above the
  dark (up to 40% of the opening's height) is searched for teeth (light, nearly grey, not lip-pink) and the longest
  run across the opening is reported. Read on the first run's stills, it took the pale inner edge of the upper lip for
  teeth (74% "row" where the eye sees none), so a fail on it would be a guess: from a still it is the wrong tool. The
  teeth's row is for a file-side measure (the teeth against the lips' line, build R's R1.5 and R5.2).
"""
from __future__ import annotations

import numpy as np

from ..look import texels as tx

LIMITS = {"jaw_off": 0.06, "wedge_deg": 9.0, "teeth_row": 0.5, "open_ratio": 0.25, "dark_l": 32.0}
OPEN_VOWELS = ("aa", "oh", "ou", "held_vowel", "ih", "E", "I", "O", "U")


def mouth(img, midline: float | None = None, limits: dict | None = None, window=(0.38, 0.45, 0.62, 0.98)) -> dict:
    """window: where the mouth is searched, as shares of the picture (x0, y0, x1, y1); the set's front still by
    default, (0, 0, 1, 1) for a crop of the lower face."""
    L_ = {**LIMITS, **(limits or {})}
    a = tx._rgb(img)
    if 1080 < a.shape[0] < 1200:            # the set writes the word under each still: the band below 1080 is not the face
        a = a[:1080]
    lab = tx.srgb_to_lab(a)
    L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
    h, w = L.shape
    mid = w / 2.0 if midline is None else float(midline)
    x0, y0, x1, y1 = int(window[0] * w), int(window[1] * h), int(window[2] * w), int(window[3] * h)
    dark = np.zeros((h, w), bool)
    dark[y0:y1, x0:x1] = L[y0:y1, x0:x1] < L_["dark_l"]
    band = (L < 15).mean(axis=1) > 0.9          # the word's band under a still (or any row that is all black) is no mouth
    dark[band] = False
    lab_id, n = tx._label(dark)
    if n == 0:
        return {"open": False}
    k = int(np.argmax(np.bincount(lab_id.ravel())[1:])) + 1
    cav = lab_id == k
    ys, xs = np.nonzero(cav)
    if len(xs) < 0.0005 * h * w:
        return {"open": False, "cavity_px": int(len(xs))}
    cx0, cx1 = int(xs.min()), int(xs.max())
    if not (cx0 <= mid <= cx1):
        # build Q: the largest dark piece does not reach the face's middle: it is not the mouth. With the lips shut
        # at rest there is no dark slit, and an eye's lashes or a nostril was read as a mouth two widths off the
        # middle (every shut consonant failed by 200%)
        return {"open": False, "cavity_px": int(len(xs)), "why": "the largest dark piece is not at the face's middle"}
    W = cx1 - cx0 + 1
    H = int(ys.max() - ys.min() + 1)
    cols = np.arange(cx0, cx1 + 1)
    top = np.full(W, np.nan)
    bot = np.full(W, np.nan)
    order = np.argsort(xs)
    xs_s, ys_s = xs[order], ys[order]
    starts = np.searchsorted(xs_s, cols)
    ends = np.searchsorted(xs_s, cols, side="right")
    for i in range(W):
        if ends[i] > starts[i]:
            yy = ys_s[starts[i]:ends[i]]
            top[i], bot[i] = yy.min(), yy.max()
    ok = np.isfinite(bot) & (np.arange(W) > W * 0.15) & (np.arange(W) < W * 0.85)
    tilt_b = float(np.degrees(np.arctan(np.polyfit(cols[ok], bot[ok], 1)[0]))) if ok.sum() > 5 else 0.0
    tilt_t = float(np.degrees(np.arctan(np.polyfit(cols[ok], top[ok], 1)[0]))) if ok.sum() > 5 else 0.0
    chroma = np.hypot(A, B)
    teeth_px = (L > 55) & (chroma < 12) & (A < 6)
    has = np.zeros(W, bool)
    for i in range(W):
        if np.isfinite(top[i]):
            t0 = int(top[i])
            band = teeth_px[max(0, int(t0 - 0.4 * H)):t0 + 2, cols[i]]
            has[i] = bool(band.any())
    gap = max(1, int(0.03 * W))
    bridged = has.copy()
    idx = np.nonzero(has)[0]
    for p, q in zip(idx[:-1], idx[1:]):
        if 1 < q - p <= gap + 1:
            bridged[p:q] = True
    runs, run = [], 0
    for v in bridged:
        if v:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    if run:
        runs.append(run)
    return {"open": H >= L_["open_ratio"] * W, "opening_w": W, "opening_h": H,
            "jaw_off": round(float(((cx0 + cx1) / 2.0 - mid) / W), 3),
            "wedge_deg": round(abs(tilt_t - tilt_b), 1), "tilt_top_deg": round(tilt_t, 1), "tilt_bottom_deg": round(tilt_b, 1),
            "teeth_row": round(max(runs) / W, 3) if runs else 0.0, "teeth_runs": len(runs),
            "teeth_cols": round(float(has.mean()), 3)}


def judge(stills: dict, limits: dict | None = None, midline: float | None = None) -> dict:
    """stills: {mark name: picture}. Fails by name and mark: the jaw off the middle (any open mark), the teeth not a
    row (open vowels)."""
    L_ = {**LIMITS, **(limits or {})}
    rows, fails, says = {}, [], []
    for name, img in stills.items():
        try:
            m = mouth(img, midline, L_)
        except Exception as e:  # noqa: BLE001 - one unreadable still is said
            rows[name] = {"error": str(e)}
            continue
        rows[name] = m
        if not m.get("open"):
            continue
        if abs(m["jaw_off"]) > L_["jaw_off"] or m["wedge_deg"] > L_["wedge_deg"]:
            fails.append(f"performance, {name}: the jaw leaves the middle of the face (the opening {m['jaw_off']:+.0%} "
                         f"of its width off the middle, a wedge of {m['wedge_deg']:.0f} degrees; limits "
                         f"{L_['jaw_off']:.0%}, {L_['wedge_deg']:g})")
        if any(v in name for v in OPEN_VOWELS):
            says.append(f"performance, {name}: teeth across {m['teeth_row']:.0%} of the opening in {m['teeth_runs']} "
                        "piece(s) (said, not judged: from a still this reads the inner lip as teeth; see the module)")
    return {"rows": rows, "fails": fails, "says": says, "limits": L_}
