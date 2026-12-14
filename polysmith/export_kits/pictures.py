"""Build P, P0.10: a model's pictures compressed for the graphics card, beside the plain ones.

A .glb keeps its pictures as PNG. Loaded as they are, each sits on the card uncompressed (four bytes a texel and a
third more for its mips); a principal person's pictures are then several hundred megabytes. Here every picture of a
.glb is compressed as the card holds it (BC7 for colour and packed pictures, BC5 for a normal map, BC4 for a
one-channel mask, each with its mip chain) and written beside the file:

    <name>.glb
    <name>_pictures/pictures.json      which picture is which, its format, its bytes on the card
    <name>_pictures/tex_<n>.res        one a picture (n: the texture's index in the file)

The encoder is the game engine's own (Godot's PortableCompressedTexture2D, made by the engine Polysmith's gate
already runs; ledger `polysmith_pictures_compressed`): it is called as a program, nothing is fetched or installed, and
the kit's reader (polysmith_glb.gd) loads the compressed picture in place of the plain one whenever the folder is
there. KTX-Software and Basis Universal were read first (ledger `ktx_software`, `basis_universal`): both read clean,
neither is used (docs/KIT.md says why).

    roles(glb) -> [{"index", "image", "role", "name"}]        every texture of the file and what it is
    compress(glb, say=None) -> {"folder", "pictures", "gpu_mb", "fails", ...}
    index_of(glb) -> the pictures.json beside a file, or None (also None when it was made for another file)
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

from .. import engines, log, paths

LOG = log.get("polysmith.export_kits.pictures")
KIT = Path(__file__).parent / "godot"
WIN = sys.platform == "win32"


def folder_for(glb: Path) -> Path:
    return Path(glb).with_name(Path(glb).stem + "_pictures")


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def roles(glb: Path) -> list[dict]:
    """Every texture of the file: its index, its image, what it is (the skin lane's own naming) and its role."""
    from ..geom.meshio import Glb
    from ..skin import weight as WT
    g = Glb.load(glb)
    texs = g.j.get("textures", [])
    named: dict[int, tuple[str, str]] = {}
    for m in g.j.get("materials", []):
        pbr = m.get("pbrMetallicRoughness") or {}
        for slot, ref in (("baseColorTexture", pbr.get("baseColorTexture")), ("normalTexture", m.get("normalTexture")),
                          ("metallicRoughnessTexture", pbr.get("metallicRoughnessTexture")),
                          ("occlusionTexture", m.get("occlusionTexture")), ("emissiveTexture", m.get("emissiveTexture"))):
            if ref:
                named.setdefault(int(ref["index"]), (f"{m.get('name', '')}.{slot}", slot))
        for k, idx in (((m.get("extras") or {}).get("polysmith_skin") or {}).get("pictures") or {}).items():
            named.setdefault(int(idx), (k, ""))
    for k, idx in (((g.j.get("extras") or {}).get("polysmith_skin") or {}).get("pictures") or {}).items():
        named.setdefault(int(idx), (k, ""))
    out = []
    for ti, t in enumerate(texs):
        nm, slot = named.get(ti, (f"texture_{ti}", ""))
        role = WT.role_of(nm.split(".")[-1] if slot == "" else nm, slot)
        if slot == "occlusionTexture":
            role = "packed"
        out.append({"index": ti, "image": t.get("source"), "name": nm, "role": role})
    return out


def materials(glb: Path) -> dict:
    """{material name: {"albedo": texture index, "normal": ..., "orm": ...}} for the kit's swap on standard materials."""
    from ..geom.meshio import Glb
    g = Glb.load(glb)
    out = {}
    for m in g.j.get("materials", []):
        pbr = m.get("pbrMetallicRoughness") or {}
        row = {}
        for key, ref in (("albedo", pbr.get("baseColorTexture")), ("normal", m.get("normalTexture")),
                         ("orm", pbr.get("metallicRoughnessTexture"))):
            if ref:
                row[key] = int(ref["index"])
        if row and m.get("name"):
            out[str(m["name"])] = row
    return out


def compress(glb: Path, say=None, minutes: float = 30, again: bool = False) -> dict:
    """Compress every picture of `glb` into <stem>_pictures/ beside it. A folder already there for this very file is
    kept (said); one made for another file is moved aside first, never deleted. Returns the index with `fails`."""
    from .. import gate
    say = say or (lambda m: None)
    glb = Path(glb)
    out = folder_for(glb)
    sha = _sha(glb)
    have = None if again else index_of(glb)
    if have is not None:
        say(f"pictures: {out.name} is already this file's ({len(have['pictures'])} pictures, {have['gpu_mb']} MB on the card)")
        return {**have, "folder": str(out), "fails": [], "kept": True}
    if out.exists():
        aside = out.with_name(f"{out.name}_moved_{log.local_now():%Y%m%d-%H%M%S}")
        out.rename(aside)
        say(f"pictures: {out.name} " + ("is made again" if again else "was made for another file") + f"; the old one moved to {aside.name}")
    paths.ensure(out)
    rows = roles(glb)
    seen: dict = {}
    todo = []
    for r in rows:                                       # two textures of one image: compressed once
        if r["image"] in seen:
            r["same_as"] = seen[r["image"]]
        else:
            seen[r["image"]] = r["index"]
            todo.append(r)
    inp = {"glb": glb.resolve().as_posix(), "kit": KIT.resolve().as_posix(), "out": out.resolve().as_posix(),
           "pictures": [{"index": r["index"], "role": r["role"], "name": r["name"]} for r in todo]}
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    exe = gate.godot_program()
    t0 = time.time()
    say(f"pictures: {len(todo)} pictures of {glb.name} to the engine's encoder")
    with open(out / "godot.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            code = subprocess.run([exe, "--path", str(paths.root() / "gate"), "--rendering-method", "forward_plus",
                                   "--windowed", "--resolution", "320x180", "--script", "res://gate_pictures.gd", "--",
                                   "--input", str(out / "input.json")], stdout=lf, stderr=subprocess.STDOUT,
                                  cwd=str(out), env=engines.child_env("godot"), timeout=minutes * 60,
                                  creationflags=(0x00004000 if WIN else 0)).returncode
        except subprocess.TimeoutExpired:
            code = -1
    secs = round(time.time() - t0, 1)
    fails, res = [], {}
    try:
        res = json.loads((out / "result.json").read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 - said
        fails.append(f"pictures: the engine wrote no result (exit {code}; see {out.name}/godot.log): {e}")
    by_index = {int(r["index"]): r for r in res.get("pictures", [])}
    pics, gpu = {}, 0
    for r in rows:
        src = by_index.get(int(r.get("same_as", r["index"])))
        if src is None or src.get("error") or not src.get("file"):
            fails.append(f"pictures: {r['name']} (texture {r['index']}) was not compressed"
                         + (f": {src['error']}" if src and src.get("error") else ""))
            continue
        if not src.get("loads"):
            fails.append(f"pictures: {r['name']} (texture {r['index']}) was written but does not load back")
            continue
        if "not compressed" in str(src.get("format")):
            fails.append(f"pictures: {r['name']} (texture {r['index']}) came out {src['format']}")
        pics[str(r["index"])] = {"file": src["file"], "name": r["name"], "role": r["role"], "format": src["format"],
                                 "size": src["size"], "gpu_bytes": src["gpu_bytes"], "file_bytes": src["file_bytes"],
                                 "mipmaps": src.get("mipmaps"), **({"same_as": r["same_as"]} if "same_as" in r else {})}
        if "same_as" not in r:
            gpu += int(src["gpu_bytes"])
    index = {"about": "Pictures of the .glb beside this folder, compressed for the graphics card (docs/KIT.md). The "
                      "kit loads each in place of the plain picture inside the file.",
             "glb": glb.name, "glb_sha256": sha, "encoder": f"the game engine's own (Godot {res.get('engine', '?')}, "
                                                           "PortableCompressedTexture2D)",
             "pictures": pics, "materials": materials(glb), "gpu_mb": round(gpu / 2 ** 20, 2),
             "file_mb": round(sum(p["file_bytes"] for p in pics.values() if "same_as" not in p) / 2 ** 20, 2),
             "seconds": secs, "made": log.local_now().isoformat(timespec="seconds")}
    if not fails:
        (out / "pictures.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    LOG.info("pictures %s: %d of %d compressed in %.1f s, %.1f MB on the card, fails %s", glb, len(pics), len(rows),
             secs, index["gpu_mb"], fails)
    say(f"pictures: {len(pics)} of {len(rows)} compressed in {secs} s: {index['gpu_mb']} MB on the card"
        + (f"; {len(fails)} fail(s)" if fails else ""))
    return {**index, "folder": str(out), "fails": fails, "exit": code}


def index_of(glb: Path) -> dict | None:
    """The compressed pictures beside a file, when they were made for this very file (its hash), else None."""
    f = folder_for(Path(glb)) / "pictures.json"
    if not f.is_file():
        return None
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None
    if d.get("glb_sha256") != _sha(Path(glb)):
        return None
    return d
