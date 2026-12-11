"""Blender add-ons Polysmith's own Blender runs use, installed into Polysmith's Blender user folder (local\\home\\blender),
never into the person's own Blender or a profile folder (retopo_install.bat).

    python -m polysmith.addons qremeshify      the latest QRemeshify release (GPL-3.0-or-later, QuadWild Bi-MDF inside)
    python -m polysmith.addons list            what is installed there

It says what it will download and how big it is, and asks first. The zip is kept in local\\downloads\\; its
blender_manifest.toml must name a GPL licence or nothing is installed. Then Blender's own command installs it:
    blender --command extension install-file -r user_default -e <zip>
with Blender's user folders under local\\ (engines.child_env), so nothing lands on C:\\ or in the user's profile.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from . import engines, log, paths

KNOWN = {"qremeshify": {"repo": "ksami/QRemeshify", "pick": ("win", "windows"), "ledger": ["qremeshify", "quadwild_bimdf"]}}


def _get(url: str, timeout: float = 60):
    req = urllib.request.Request(url, headers={"User-Agent": "Polysmith", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def latest_asset(repo: str, pick: tuple) -> dict:
    with _get(f"https://api.github.com/repos/{repo}/releases/latest") as r:
        rel = json.loads(r.read().decode("utf-8"))
    zips = [a for a in rel.get("assets") or [] if a["name"].lower().endswith(".zip")]
    win = [a for a in zips if any(w in a["name"].lower() for w in pick)]
    a = (win or zips or [None])[0]
    if not a:
        raise RuntimeError(f"the latest release of {repo} has no .zip to install")
    return {"tag": rel.get("tag_name"), "name": a["name"], "size": a["size"], "url": a["browser_download_url"]}


def check_zip(z: Path) -> dict:
    with zipfile.ZipFile(z) as zf:
        man = next((n for n in zf.namelist() if n.endswith("blender_manifest.toml")), None)
        if not man:
            raise RuntimeError(f"{z.name} has no blender_manifest.toml: not a Blender extension")
        text = zf.read(man).decode("utf-8", "replace")
    lic = [ln for ln in text.splitlines() if "SPDX:" in ln and not ln.lstrip().startswith("#")]
    if not any("GPL" in ln for ln in lic):
        raise RuntimeError(f"{z.name}'s manifest names {lic or 'no licence'}; nothing installed")
    return {"manifest": man, "licence": [ln.strip().strip(",").strip('"') for ln in lic]}


def install(name: str, yes: bool = False, say=print) -> dict:
    from .blender import program
    k = KNOWN[name]
    a = latest_asset(k["repo"], k["pick"])
    say(f"{name}: {a['name']} ({a['size'] / 1048576:.1f} MB) from github.com/{k['repo']}, release {a['tag']}")
    if not yes and input("Download it and install it into Polysmith's own Blender (local\\home\\blender)? Y/N: ").strip().lower() != "y":
        return {"installed": False, "why": "not asked for"}
    dl = paths.ensure(paths.local() / "downloads")
    z = dl / a["name"]
    if not z.is_file() or z.stat().st_size != a["size"]:
        with _get(a["url"], timeout=600) as r, open(z.with_suffix(".part"), "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        z.with_suffix(".part").replace(z)
    lic = check_zip(z)
    say(f"licence in its manifest: {', '.join(lic['licence'])}")
    exe = program()
    cmd = [exe, "--factory-startup", "--command", "extension", "install-file", "-r", "user_default", "-e", str(z)]
    p = subprocess.run(cmd, capture_output=True, text=True, env=engines.child_env("blender"), timeout=600)
    say((p.stdout or "")[-2000:] + (p.stderr or "")[-2000:])
    if p.returncode != 0:
        raise RuntimeError(f"Blender could not install it (exit {p.returncode})")
    return {"installed": True, "zip": str(z), "release": a["tag"], **lic, "ledger": k["ledger"]}


def listing(say=print) -> int:
    from .blender import program
    p = subprocess.run([program(), "--factory-startup", "--command", "extension", "list"], capture_output=True, text=True,
                       env=engines.child_env("blender"), timeout=300)
    say(p.stdout[-4000:] or p.stderr[-2000:])
    return p.returncode


def main(argv=None) -> int:
    paths.apply_env()
    a = list(sys.argv[1:] if argv is None else argv)
    with log.run("addons", a) as r:
        if not a or a[0] == "list":
            return listing(r.say)
        if a[0] not in KNOWN:
            r.say(f"Polysmith knows how to install: {', '.join(KNOWN)}")
            return 2
        try:
            res = install(a[0], yes="--yes" in a, say=r.say)
        except Exception as e:  # noqa: BLE001
            r.say(f"Not installed: {type(e).__name__}: {e}")
            r.result({"ok": False})
            return 1
        r.result(res)
        r.say("Installed." if res.get("installed") else "Nothing installed.")
        if res.get("installed"):
            listing(r.say)
        return 0 if res.get("installed") else 1


if __name__ == "__main__":
    sys.exit(main())
