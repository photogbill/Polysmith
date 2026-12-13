"""Dem Bones (EA SEED, BSD 3-Clause) through Polysmith's small C interface (body/native/dembones_c.cpp), by ctypes.

Smooth skinning decomposition with rigid bones (Le and Deng, 2012) as EA SEED wrote it: a moving mesh of fixed
topology in, a handful of bones, their weights and their motion out. body.bake_sim turns a simulated garment into
bones this way, so a baked cloth motion plays as an ordinary animation.

Only the library is built (its headers and Eigen's), never its command-line tool, which links the Autodesk FBX SDK.
`build_dembones.bat` fetches the pinned sources and builds local\\native\\psdb.dll (local/native/libpsdb.so elsewhere).

    available()                     -> {"ok": bool, "path", "version" | "why", "fix"}
    decompose(rest, frames, tris, bones, ...) -> {"weights" (bones x n), "transforms" (frames x bones x 4 x 4), "rmse"}
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

import numpy as np

from .. import paths

LIB_NAMES = {"win32": "psdb.dll", "darwin": "libpsdb.dylib"}
COMMIT = "09b899b4158ebb59c0c7a7f58e996eef52be77e3"


def lib_path() -> Path:
    return paths.local() / "native" / LIB_NAMES.get(sys.platform, "libpsdb.so")


_LIB = None


def _load():
    global _LIB
    if _LIB is not None:
        return _LIB
    p = lib_path()
    if not p.is_file():
        raise FileNotFoundError(f"the Dem Bones library is not built ({p}). Run build_dembones.bat.")
    lib = ctypes.CDLL(str(p))
    lib.psdb_version.restype = ctypes.c_char_p
    lib.psdb_last_error.restype = ctypes.c_char_p
    D = ctypes.POINTER(ctypes.c_double)
    I = ctypes.POINTER(ctypes.c_int)
    lib.psdb_decompose.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, D, D, I, ctypes.c_int, ctypes.c_int, D, D, I, D,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_double,
                                   ctypes.c_double, ctypes.c_int, I, D, D, D]
    lib.psdb_decompose.restype = ctypes.c_int
    _LIB = lib
    return lib


def available() -> dict:
    try:
        lib = _load()
        return {"ok": True, "path": str(lib_path()), "version": lib.psdb_version().decode()}
    except (OSError, FileNotFoundError) as e:
        return {"ok": False, "path": str(lib_path()), "why": str(e), "fix": "run build_dembones.bat (it asks before it "
                "downloads Dem Bones' pinned sources and Eigen, and needs a C++ compiler: Visual Studio Build Tools or "
                "MinGW-w64)"}


def _ptr(a, t=ctypes.c_double):
    return a.ctypes.data_as(ctypes.POINTER(t)) if a is not None else None


def decompose(rest: np.ndarray, frames: np.ndarray, tris: np.ndarray, bones: int, iters: int = 30, init_iters: int = 10,
              trans_iters: int = 5, weight_iters: int = 3, nnz: int = 4, smooth: float = 1e-4, weight_eps: float = 1e-6,
              w_init: np.ndarray | None = None, m_init: np.ndarray | None = None, lock_m: np.ndarray | None = None,
              lock_w: np.ndarray | None = None, start: str = "ours") -> dict:
    """rest (n,3); frames (f,n,3); tris (t,3). weight_eps: Dem Bones' own epsilon (default there 1e-15) is also the
    floor of its smoothing graph's edge weights, which are 1 / (how much an edge changes length + eps): on a mesh whose
    edges barely stretch (cloth, or any skinned motion) they blow up and the weights never leave their first, rigid
    clusters. 1e-6 keeps them finite (found on the subject's walk: 42 mm error at 1e-15). With w_init (b,n) and m_init (f,b,4,4) the solve starts from them (lock_m:
    bones whose motion is kept, lock_w: how much of each vertex's given weights is kept)."""
    lib = _load()
    if w_init is None and start == "ours":
        w_init, m_init = start_clusters(np.asarray(rest, float), np.asarray(frames, float), bones)
    frames = np.ascontiguousarray(frames, np.float64)
    tris = np.ascontiguousarray(tris, np.int32)
    nV, nF = len(rest), len(frames)
    nb0 = 0 if w_init is None else int(w_init.shape[0])
    nmax = max(bones, nb0) * 2 + 4
    w_out = np.zeros((nmax, nV))
    m_out = np.zeros((nF, nmax, 4, 4))
    nb = ctypes.c_int(0)
    err = ctypes.c_double(0)
    wi = None if w_init is None else np.ascontiguousarray(w_init, np.float64)
    mi = None if m_init is None else np.ascontiguousarray(m_init, np.float64)
    lm = None if lock_m is None else np.ascontiguousarray(lock_m, np.int32)
    lw = None if lock_w is None else np.ascontiguousarray(lock_w, np.float64)
    code = lib.psdb_decompose(nV, nF, len(tris), _ptr(rest), _ptr(frames), _ptr(tris, ctypes.c_int), int(bones), nb0,
                              _ptr(wi), _ptr(mi), _ptr(lm, ctypes.c_int), _ptr(lw), int(iters), int(init_iters),
                              int(trans_iters), int(weight_iters), int(nnz), float(smooth), float(weight_eps), nmax, ctypes.byref(nb),
                              _ptr(w_out), _ptr(m_out), ctypes.byref(err))
    if code != 0:
        raise RuntimeError("Dem Bones: " + lib.psdb_last_error().decode(errors="replace"))
    k = nb.value
    return {"bones": k, "weights": w_out[:k], "transforms": m_out[:, :k], "rmse": float(err.value),
            "version": lib.psdb_version().decode()}


def _procrustes(A, B):
    ma, mb = A.mean(0), B.mean(0)
    U, _, Vt = np.linalg.svd((B - mb).T @ (A - ma))
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = mb - R @ ma
    return M


def start_clusters(rest: np.ndarray, frames: np.ndarray, bones: int, seed: int = 3) -> tuple:
    """Our own start for the solve: the vertices grouped by how they move (k-means on their paths), each group's rigid
    motion per frame. Dem Bones' own start (its clustering) left the subject's walk in rigid pieces that its weight
    step never blended (42 mm error); started from these, its weight and bone steps do the work."""
    from scipy.cluster.vq import kmeans2
    paths = (frames - rest[None]).transpose(1, 0, 2).reshape(len(rest), -1)
    feat = np.c_[paths, rest * 2.0]
    rng = np.random.default_rng(seed)
    _, lab = kmeans2(feat, bones, minit="++", seed=rng)
    groups = [g for g in range(bones) if (lab == g).sum() >= 4]
    W = np.zeros((len(groups), len(rest)))
    M = np.zeros((len(frames), len(groups), 4, 4))
    for b, g in enumerate(groups):
        sel = lab == g
        W[b, sel] = 1
        for f in range(len(frames)):
            M[f, b] = _procrustes(rest[sel], frames[f][sel])
    W[:, W.sum(0) == 0] = 1.0 / len(groups)
    return W, M


def replay(rest: np.ndarray, weights: np.ndarray, transforms: np.ndarray) -> np.ndarray:
    """The decomposition played back: (f, n, 3)."""
    Ph = np.c_[rest, np.ones(len(rest))]
    out = np.zeros((len(transforms), len(rest), 3))
    for f in range(len(transforms)):
        moved = np.einsum("bij,nj->bni", transforms[f], Ph)[:, :, :3]          # (b, n, 3)
        out[f] = np.einsum("bn,bni->ni", weights, moved)
    return out
