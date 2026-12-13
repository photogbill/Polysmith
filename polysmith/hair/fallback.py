"""R9, hair.fallback: a ready hairstyle fitted to the scalp, for hair the shell cannot be read from (tight curls, very
fine hair) or when asked.

The library: MakeHuman's own hair (CC0, in the system assets Phase 0 fetched: afro01, bob01, bob02, braid01, long01,
ponytail01, short01 to short04). Each is a mesh made for MakeHuman's base mesh (hm08), whose eye joints are in its own
file, so the fit is a similarity: the base mesh's eye centres onto the fitted head's eyeball centres (one scale, no
turn: both face +Z with Y up), then every hair vertex that lands inside the skull is pushed out to two millimetres over
the template's skin by its nearest point. The colour is the style's own texture, its brightness kept and its colour
moved to the target's hair colour; its cut-out is kept.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .. import paths
from . import common as C

STYLES = ["afro01", "bob01", "bob02", "braid01", "long01", "ponytail01", "short01", "short02", "short03", "short04"]
OUT_MM = 2.0


def mh_root() -> Path:
    return paths.root() / "templates" / "makehuman" / "files"


def _obj(path: Path):
    V, VT, F, FT, groups, cur = [], [], [], [], {}, None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                V.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vt "):
                VT.append([float(x) for x in line.split()[1:3]])
            elif line.startswith("g "):
                cur = line.split(None, 1)[1].strip()
            elif line.startswith("f "):
                c = [x.split("/") for x in line.split()[1:]]
                vi = [int(x[0]) - 1 for x in c]
                ti = [int(x[1]) - 1 if len(x) > 1 and x[1] else -1 for x in c]
                for j in range(1, len(vi) - 1):
                    F.append([vi[0], vi[j], vi[j + 1]])
                    FT.append([ti[0], ti[j], ti[j + 1]])
                if cur:
                    groups.setdefault(cur, set()).update(vi)
    return np.asarray(V), (np.asarray(VT) if VT else None), np.asarray(F), np.asarray(FT), groups


def base_eyes() -> tuple[np.ndarray, np.ndarray]:
    base = mh_root() / "mpfb2" / "3dobjs" / "base.obj"
    if not base.is_file():
        raise C.HairError(f"MakeHuman's base mesh is not fetched ({base}): run fetch.bat")
    V, _vt, _f, _ft, g = _obj(base)
    l = V[sorted(g["joint-l-eye"])].mean(0)
    r = V[sorted(g["joint-r-eye"])].mean(0)
    return l, r


def fit(style: str, eyes: tuple, Pt: np.ndarray, Fs: np.ndarray, k: float, hair_rgb) -> dict:
    if style not in STYLES:
        raise C.HairError(f"no library style {style!r}; the styles are {', '.join(STYLES)}")
    d = mh_root() / "makehuman_system_assets" / "hair" / style
    V, VT, F, FT, _g = _obj(d / f"{style}.obj")
    bl, br = base_eyes()
    eL, eR = eyes
    s = float(np.linalg.norm(eL - eR) / max(np.linalg.norm(bl - br), 1e-12))
    P = (V - (bl + br) / 2) * s + (eL + eR) / 2
    # out of the skull: every vertex inside the template's skin goes to OUT_MM over it
    mm = 0.001 / k
    q, f, dist = C.closest_on_mesh(Pt, Fs, P, k=8)
    Ns = C.face_normals(Pt, Fs)[f]
    inside = ((P - q) * Ns).sum(1) < OUT_MM * mm
    inside &= dist < 30 * mm
    P[inside] = q[inside] + Ns[inside] * OUT_MM * mm
    # one vertex per (position, texture corner) for glTF
    pairs = np.stack([F.ravel(), np.where(FT.ravel() >= 0, FT.ravel(), 0)], 1)
    uniq, inv = np.unique(pairs, axis=0, return_inverse=True)
    Pv = P[uniq[:, 0]]
    UV = VT[uniq[:, 1]].copy() if VT is not None else np.zeros((len(uniq), 2))
    UV[:, 1] = 1.0 - UV[:, 1]
    Fv = inv.reshape(-1, 3)
    tex_file = next((p for p in d.glob("*.png") if "thumb" not in p.name), None)
    tex = Image.open(tex_file).convert("RGBA") if tex_file else Image.new("RGBA", (64, 64), (60, 40, 30, 255))
    a = np.asarray(tex, np.float64)
    lum = a[..., :3].mean(2, keepdims=True)
    m = float(lum[a[..., 3] > 128].mean()) if (a[..., 3] > 128).any() else 128.0
    rgb = np.clip(lum / max(m, 1e-6) * np.asarray(hair_rgb, float)[None, None, :], 0, 255)
    out = Image.fromarray(np.dstack([rgb, a[..., 3:]]).round().astype(np.uint8), "RGBA")
    return {"P": Pv, "F": Fv, "UV": UV, "N": C.vertex_normals(Pv, Fv), "texture": out,
            "res": {"style": style, "scale": round(s, 5), "vertices_pushed_out": int(inside.sum()),
                    "triangles": int(len(Fv)), "texture": tex_file.name if tex_file else None}}


CROWN_CRUMPLE_DEG = 32.0   # build 3c, C7: the generated hair over the skull this crumpled (median face against its
                           # neighbourhood) is tight curls; the strands and the flow come from a field smoothed past them


STRANDS_FIRST_TIERS = ("principal", "film")   # build F, F5: these go strand first (a full groom, strips cut from it)


def route(strands_res: dict | None, flow_views: list | None, marks: dict, crown_crumple: float | None = None,
          tier: str | None = None) -> dict:
    """Which way a hairstyle goes, by rule: 'cards' (strands and cards), 'solid' for braids (they stay shell and sway),
    'library' for tight curls. Tight curls: strands that turn a lot per centimetre, or flow pictures that are not sure of
    any direction (a tight curl has none at the size the views see it)."""
    why = []
    turn = (strands_res or {}).get("turn_deg_per_cm")
    coh = None
    if flow_views:
        coh = float(np.mean([v.get("coherence_colour", 0) for v in flow_views]))
    curly = (turn is not None and turn > 35.0) or (coh is not None and coh < 0.25)
    if crown_crumple is not None:
        why.append(f"the generated hair over the skull turns {crown_crumple:.0f} degrees from its neighbourhood at the "
                   f"median (tight curls: over {CROWN_CRUMPLE_DEG:.0f})")
        curly = curly or crown_crumple > CROWN_CRUMPLE_DEG
    if turn is not None:
        why.append(f"strands turn {turn:.1f} degrees a centimetre (tight curls: over 35)")
    if coh is not None:
        why.append(f"flow pictures' mean coherence {coh:.2f} (tight curls: under 0.25)")
    braids = [n for n, m in marks.items() if m["role"] == "braid"]
    if braids:
        why.append(f"braid marks {', '.join(braids)}: they stay solid shell with a chain each")
    way = "library" if curly else "cards"
    if way == "cards" and tier in STRANDS_FIRST_TIERS:
        # build F, F5: a principal person's hair goes strand first: the groom made full (twice the tier's strands),
        # Blender's curves from it where Blender is, the strips cut from that groom and their tiles rendered from it,
        # the shell only underneath; lower tiers keep the strips from the guide strands alone
        way = "strands_first"
        why.append(f"tier {tier}: strand first (a full groom, the strips cut from it, their tiles rendered from it)")
    elif way == "cards" and tier:
        why.append(f"tier {tier}: strips from the guide strands (strand first is for {', '.join(STRANDS_FIRST_TIERS)})")
    return {"route": way, "braids_solid": braids, "why": why, "tier": tier}



def fit_outline(P: np.ndarray, target_hair: np.ndarray, centre: np.ndarray, below_y: float) -> tuple[np.ndarray, dict]:
    """A library style already on the head (fit) stretched to the target hair's outline (build 3b, L5): across (x) and
    front to back (z) about the head's middle by the ratio of the two hairs' spans, and down so its lowest point meets
    the target hair's lowest, only below below_y (the eyes), so the crown keeps the style's own fit. Returns (P, what)."""
    P = P.copy()
    lo_t, hi_t = target_hair.min(0), target_hair.max(0)
    lo_s, hi_s = P.min(0), P.max(0)
    sx = float(np.clip((hi_t[0] - lo_t[0]) / max(hi_s[0] - lo_s[0], 1e-9), 0.7, 1.6))
    sz = float(np.clip((hi_t[2] - lo_t[2]) / max(hi_s[2] - lo_s[2], 1e-9), 0.7, 1.6))
    P[:, 0] = centre[0] + (P[:, 0] - centre[0]) * sx
    P[:, 2] = centre[2] + (P[:, 2] - centre[2]) * sz
    low = P[:, 1] < below_y
    sy = 1.0
    if low.any() and below_y > lo_s[1]:
        sy = float(np.clip((below_y - lo_t[1]) / max(below_y - lo_s[1], 1e-9), 0.5, 2.5))
        P[low, 1] = below_y - (below_y - P[low, 1]) * sy
    return P, {"stretched_across": round(sx, 3), "stretched_front_to_back": round(sz, 3), "stretched_down": round(sy, 3)}
