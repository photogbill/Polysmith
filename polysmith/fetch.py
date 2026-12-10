"""Fetching what Phase 0 names: the template assets and the licence texts, each saved beside what it covers.

    templates/<name>/SOURCE.json     what to fetch, from where (pinned), and which licence covers it (in git)
    templates/<name>/LICENSE ...     the licence file(s), beside the template (in git)
    templates/<name>/files/          the fetched files themselves (git-ignored: fetched again on any computer)
    templates/<name>/files/FETCHED.json   what was fetched, when, from where, with each file's size and SHA-256
    docs/licences/FETCH.json         licence pages and model cards to save into docs/licences/

A file already on the disk with the right size (and, when the source gives one, the right hash) is not fetched again,
so a stopped fetch can simply be run again. Every file goes to a .part name first and is renamed when complete.
Nothing here deletes anything.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request
import zipfile
from pathlib import Path

from . import paths


def templates_dir() -> Path:
    return paths.root() / "templates"


def git_blob_sha1(path: Path) -> str:
    h = hashlib.sha1()
    h.update(b"blob %d\0" % path.stat().st_size)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _good(path: Path, f: dict) -> bool:
    if not path.is_file():
        return False
    if f.get("size") is not None and path.stat().st_size != int(f["size"]):
        return False
    if f.get("git_blob_sha1"):
        return git_blob_sha1(path) == f["git_blob_sha1"]
    if f.get("sha256"):
        return sha256(path) == f["sha256"]
    return True


def download(urls: list[str], target: Path, say=print, timeout: float = 120) -> str:
    """Fetch the first url that answers into target (through target.part). Returns the url used."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    last = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Polysmith"})
            with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as out:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            part.replace(target)
            return url
        except Exception as e:  # noqa: BLE001 — try the next mirror
            last = e
            say(f"   {url}: {e}")
    raise RuntimeError(f"none of {len(urls)} address(es) answered for {target.name}: {last}")


def fetch_template(name: str, say=print, limit_seconds: float | None = None) -> dict:
    """Fetch one template set from its SOURCE.json. Returns a summary; stops early (cleanly) after limit_seconds."""
    folder = templates_dir() / name
    src = json.loads((folder / "SOURCE.json").read_text(encoding="utf-8"))
    t0 = time.time()
    got, had, failed, record = 0, 0, [], []
    for f in src.get("files", []):
        path = folder / f["path"]
        urls = [f["url"]] + list(f.get("mirrors") or [])
        if _good(path, f):
            had += 1
        else:
            if limit_seconds and time.time() - t0 > limit_seconds:
                return {"name": name, "fetched": got, "already": had, "failed": failed, "stopped_early": True}
            try:
                used = download(urls, path, say)
                if not _good(path, f):
                    failed.append(f"{f['path']}: fetched but its size or hash is not what the source lists")
                    continue
                got += 1
                say(f"   {f['path']} ({path.stat().st_size / 1e6:.1f} MB) from {used}")
            except Exception as e:  # noqa: BLE001
                failed.append(f"{f['path']}: {e}")
                continue
        record.append({"path": f["path"], "size": path.stat().st_size, "sha256": sha256(path), "from": f["url"]})
        if f.get("unzip") and path.suffix.lower() == ".zip":
            dest = folder / f["unzip"]
            if not (dest / ".unzipped").exists():
                with zipfile.ZipFile(path) as z:
                    z.extractall(dest)
                (dest / ".unzipped").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
                say(f"   unpacked {f['path']} into {f['unzip']}")
            for lic in _licence_files_in(dest):
                say(f"   licence file inside the pack: {lic.relative_to(folder)}")
    for p in src.get("pages", []):                      # the pack's own web page, kept beside it
        path = folder / p["path"]
        if not path.exists():
            try:
                download([p["url"]], path, say)
                say(f"   saved {p['path']}")
            except Exception as e:  # noqa: BLE001
                failed.append(f"{p['path']}: {e}")
    if not failed:
        (folder / "files").mkdir(parents=True, exist_ok=True)
        (folder / "files" / "FETCHED.json").write_text(json.dumps({
            "name": name, "fetched_on": time.strftime("%Y-%m-%d %H:%M:%S"), "source": src.get("source"),
            "commit": src.get("commit"), "licence_key": src.get("licence_key"), "files": record}, indent=1), encoding="utf-8")
    return {"name": name, "fetched": got, "already": had, "failed": failed, "stopped_early": False}


def _licence_files_in(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [p for p in folder.rglob("*") if p.is_file() and p.name.lower().split(".")[0] in ("license", "licence", "copying")]


def template_status(name: str) -> dict:
    folder = templates_dir() / name
    src = json.loads((folder / "SOURCE.json").read_text(encoding="utf-8"))
    done = (folder / "files" / "FETCHED.json").exists()
    present = sum(1 for f in src.get("files", []) if (folder / f["path"]).is_file())
    lic = (folder / src["licence_file"]).exists() if src.get("licence_file") else None
    return {"name": name, "complete": done, "files_present": present, "files_listed": len(src.get("files", [])),
            "licence_file_beside": lic, "licence_key": src.get("licence_key")}


def all_templates() -> list[str]:
    return sorted(p.parent.name for p in templates_dir().glob("*/SOURCE.json"))


def fetch_licence_pages(say=print) -> dict:
    """The licence pages and model cards listed in docs/licences/FETCH.json, saved into docs/licences/."""
    lst = json.loads((paths.root() / "docs" / "licences" / "FETCH.json").read_text(encoding="utf-8"))
    got, had, failed = 0, 0, []
    for item in lst["pages"]:
        path = paths.root() / "docs" / "licences" / item["path"]
        if path.exists() and path.stat().st_size > 0:
            had += 1
            continue
        try:
            download([item["url"]] + list(item.get("mirrors") or []), path, say)
            got += 1
            say(f"   saved docs/licences/{item['path']}")
        except Exception as e:  # noqa: BLE001
            failed.append(f"{item['path']}: {e}")
    return {"fetched": got, "already": had, "failed": failed}
