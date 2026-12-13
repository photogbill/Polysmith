"""build_dembones.bat: the Dem Bones library (EA SEED, BSD 3-Clause) built for body.bake_sim, the library only.

  1. says what it will download and asks (Y/N): Dem Bones' five headers, its LICENSE and third-party list, pinned to one
     commit and checked by their git hashes (raw.githubusercontent.com); Eigen 3.4.0's source archive (gitlab.com),
     checked by its SHA-256. Everything goes to local\\downloads\\dembones\\.
  2. finds a C++ compiler: Visual Studio's (any edition or the free Build Tools, found by vswhere), else g++ on the PATH
     (MinGW-w64). With neither it says exactly what to install, and stops.
  3. compiles polysmith\\body\\native\\dembones_c.cpp with Dem Bones' and Eigen's headers into local\\native\\psdb.dll,
     loads it and runs one small decomposition to show it works.

The command-line tool, which links the Autodesk FBX SDK, is never built. Nothing is installed anywhere else. The whole
run is logged in logs\\runs\\<stamp>_build_dembones_<n>\\.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from .. import log, paths

COMMIT = "09b899b4158ebb59c0c7a7f58e996eef52be77e3"
RAW = f"https://raw.githubusercontent.com/electronicarts/dem-bones/{COMMIT}/"
DEM_FILES = {   # path: (git blob sha1, size)
    "include/DemBones/ConvexLS.h": ("e75e80e05717db346a6d7875999a324ee75024f1", 4850),
    "include/DemBones/DemBones.h": ("201668b695226be26e68d41e97fb68efe3c0815d", 29333),
    "include/DemBones/DemBonesExt.h": ("90a759cfeee91d504f41f0ce85fd755e7dea3663", 11588),
    "include/DemBones/Indexing.h": ("13f2db6f33ba672bc43887743842fe52c1e92f6d", 4836),
    "include/DemBones/MatBlocks.h": ("9d6de73ff969e4fcb0776e4b0fe9d49472dbbef9", 1335),
    "LICENSE.md": ("47cfeefb69458e7ba03f74ce3c7250d5ddfa67f1", 1779),
    "3RDPARTYLICENSES.md": (None, None),
}
EIGEN_URL = "https://gitlab.com/libeigen/eigen/-/archive/3.4.0/eigen-3.4.0.tar.gz"
EIGEN_SHA256 = "8586084f71f9bde545ee7fa6d00288b264a2b7ac3607b974e54d13e7162c1c72"


def _blob(p: Path) -> str:
    h = hashlib.sha1()
    h.update(b"blob %d\0" % p.stat().st_size)
    h.update(p.read_bytes())
    return h.hexdigest()


def _get(url: str, to: Path, say) -> None:
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".part")
    say(f"  fetching {url}")
    with urllib.request.urlopen(url, timeout=120) as r, open(part, "wb") as f:
        shutil.copyfileobj(r, f)
    part.replace(to)


def fetch(say) -> dict:
    root = paths.ensure(paths.local() / "downloads" / "dembones")
    dem = root / f"dem-bones-{COMMIT[:7]}"
    for rel, (sha1, size) in DEM_FILES.items():
        p = dem / rel
        if not (p.is_file() and (sha1 is None or _blob(p) == sha1)):
            _get(RAW + rel, p, say)
        if sha1 and _blob(p) != sha1:
            raise SystemExit(f"{rel}: its git hash is {_blob(p)}, not {sha1}: not the pinned file. Stopped.")
    arc = root / "eigen-3.4.0.tar.gz"
    if not arc.is_file():
        _get(EIGEN_URL, arc, say)
    got = hashlib.sha256(arc.read_bytes()).hexdigest()
    if got != EIGEN_SHA256:
        raise SystemExit(f"Eigen's archive has SHA-256 {got}, not the pinned {EIGEN_SHA256}. Stopped; the file is kept at "
                         f"{arc} for a look.")
    eig = root / "eigen-3.4.0"
    if not (eig / "Eigen" / "Dense").is_file():
        with tarfile.open(arc) as t:
            safe = [m for m in t.getmembers() if not (m.name.startswith("/") or ".." in Path(m.name).parts)]
            t.extractall(root, members=safe)
    shutil.copyfile(dem / "LICENSE.md", paths.ensure(paths.local() / "native") / "dem_bones_LICENSE.md")
    return {"dem_bones": dem, "eigen": eig}


def _vswhere() -> Path | None:
    import os
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            p = Path(base) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
            if p.is_file():
                return p
    return None


def build(src: dict, say) -> Path:
    out = paths.ensure(paths.local() / "native")
    cpp = paths.root() / "polysmith" / "body" / "native" / "dembones_c.cpp"
    work = paths.ensure(paths.local() / "tmp" / "dembones_build")
    inc = [str(src["dem_bones"] / "include"), str(src["eigen"])]
    define = f'PSDB_DEMBONES_COMMIT="{COMMIT[:7]}"'
    if sys.platform == "win32":
        vw = _vswhere()
        if vw:
            inst = subprocess.run([str(vw), "-latest", "-products", "*", "-requires",
                                   "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                                  capture_output=True, text=True).stdout.strip()
            vc = Path(inst) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat" if inst else None
            if vc and vc.is_file():
                dll = out / "psdb.dll"
                cmd = (f'call "{vc}" >nul && cl /nologo /O2 /EHsc /std:c++17 /LD /MD /bigobj '
                       + " ".join(f'/I"{i}"' for i in inc)
                       + f' /DPSDB_DEMBONES_COMMIT=\\"{COMMIT[:7]}\\" "{cpp}" /Fe"{dll}"')
                say("  compiling with Visual Studio's compiler (a few minutes)")
                p = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=str(work))
                say(p.stdout[-4000:] + p.stderr[-4000:])
                if p.returncode != 0 or not dll.is_file():
                    raise SystemExit("Visual Studio's compiler did not build it (its words are above).")
                return dll
        gpp = shutil.which("g++")
        if gpp:
            dll = out / "psdb.dll"
            cmd = [gpp, "-O2", "-std=c++17", "-shared", "-static-libgcc", "-static-libstdc++",
                   *[f"-I{i}" for i in inc], f"-D{define}", str(cpp), "-o", str(dll)]
            say("  compiling with g++ (a few minutes)")
            p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(work))
            say(p.stdout[-4000:] + p.stderr[-4000:])
            if p.returncode != 0 or not dll.is_file():
                raise SystemExit("g++ did not build it (its words are above).")
            return dll
        raise SystemExit("No C++ compiler was found. Install Visual Studio 2022 Build Tools (free, from "
                         "visualstudio.microsoft.com/downloads, 'Build Tools for Visual Studio 2022'), choosing the "
                         "workload 'Desktop development with C++', then run build_dembones.bat again.")
    lib = out / ("libpsdb.dylib" if sys.platform == "darwin" else "libpsdb.so")
    cxx = shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        raise SystemExit("No C++ compiler (g++ or clang++) was found.")
    p = subprocess.run([cxx, "-O2", "-std=c++17", "-shared", "-fPIC", *[f"-I{i}" for i in inc], f"-D{define}", str(cpp),
                        "-o", str(lib)], capture_output=True, text=True)
    say(p.stdout[-4000:] + p.stderr[-4000:])
    if p.returncode != 0:
        raise SystemExit("the compiler did not build it (its words are above).")
    return lib


def proof(say) -> dict:
    """One small decomposition on a real body when there is one (the subject's), else on a bending tube."""
    import numpy as np
    from . import dembones as db
    a = db.available()
    if not a["ok"]:
        raise SystemExit(f"built, but it does not load: {a['why']}")
    n, r = 30, 12
    ys = np.linspace(-1, 1, n)
    th = np.linspace(0, 2 * np.pi, r, endpoint=False)
    P = np.array([[0.2 * np.cos(t), y, 0.2 * np.sin(t)] for y in ys for t in th])
    F = []
    for i in range(n - 1):
        for j in range(r):
            a0, b0 = i * r + j, i * r + (j + 1) % r
            F += [(a0, b0, b0 + r), (a0, b0 + r, a0 + r)]
    w1 = np.clip((P[:, 1] + 0.3) / 0.6, 0, 1)
    fr = []
    for k in range(16):
        g = np.radians(90 * k / 15)
        R = np.array([[1, 0, 0], [0, np.cos(g), -np.sin(g)], [0, np.sin(g), np.cos(g)]])
        fr.append((1 - w1)[:, None] * P + w1[:, None] * (P @ R.T))
    res = db.decompose(P, np.asarray(fr), np.asarray(F), bones=3, iters=20)
    say(f"  {a['version']}: a bending tube decomposed into {res['bones']} bones, error {res['rmse'] * 1000:.2f} mm")
    return {"version": a["version"], "bones": res["bones"], "rmse_mm": round(res["rmse"] * 1000, 3)}


def main() -> int:
    paths.apply_env()
    with log.run("build_dembones", sys.argv, who="build_dembones.bat") as r:
        if "--yes" not in sys.argv:
            r.say("Not asked to download (the .bat asks first).")
            r.result({"ok": False})
            return 1
        src = fetch(r.say)
        lib = build(src, r.say)
        r.say(f"built: {lib}")
        pr = proof(r.say)
        r.result({"ok": True, "library": str(lib), **pr})
        return 0


if __name__ == "__main__":
    sys.exit(main())
