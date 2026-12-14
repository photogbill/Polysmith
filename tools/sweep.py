"""The sweep before a release: every file that would be pushed, checked for names and private paths.

    python tools\\sweep.py [--report <file>]          exit 0 when clean, 1 when something was found

It uses the repository's own check (polysmith/commit_check.py: attribution lines, and every word in the git-ignored
local\\commit_words.txt) on the whole text of every file git would push, and adds what a commit message cannot hold:

  - a path on this computer: a drive letter followed by a folder (D:\\..., E:/...), a user folder (C:\\Users\\<name>,
    /Users/<name>, /home/<name>), or a private network address;
  - any distinctive part of a path or file name this computer's own settings name (local\\*.json: the ComfyUI folders,
    the test subjects' files, the card lock), so a person's or a game's name that only lives in a file name is caught too.

Generic examples a page may show are allowed: C:\\Program Files, the system drive by itself, %LOCALAPPDATA%, 127.0.0.1.
It reads only; it changes nothing. Files git ignores (local\\, work\\, logs\\) are never pushed and are not read.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from polysmith import commit_check  # noqa: E402

TEXT_EXT = {".py", ".md", ".txt", ".json", ".bat", ".gd", ".js", ".css", ".html", ".cfg", ".godot", ".tres", ".tscn",
            ".toml", ".yml", ".yaml", ".csv", ".gitignore", ".cpp", ".h", ".ini", ""}
DRIVE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]):[\\/]+([^\s\\/\"'`<>|*?,;)\]]+)")
USERS = re.compile(r"(?i)(?:[A-Za-z]:[\\/]+Users[\\/]+|/Users/|/home/)([A-Za-z0-9._-]+)")
LAN = re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
ALLOWED_DRIVE = {"program files", "program files (x86)", "program", "windows", "python", "python310", "python311", "python312",
                 "path", "somewhere", "tools", "ai", "users"}       # generic examples a page shows (E:\\Tools\\Polysmith, D:\\somewhere)
ALLOWED_USERS = {"name", "you", "user", "username", "<name>", "me", "someone", "runner"}
GENERIC = {"polysmith", "local", "work", "logs", "models", "output", "input", "comfyui", "custom_nodes", "engines",
           "blender", "godot", "python", "venv", "scripts", "users", "program", "files", "windows", "temp", "tmp", "cache",
           "model", "picture", "portrait", "target", "body", "head", "hair", "test", "tests", "glb", "png", "json",
           "out", "lock", "card", "main", "default", "studio", "rigging", "rig", "art", "data", "backup", "game", "games",
           "assets", "templates", "stages", "with", "from", "subject", "chair", "the", "and", "applications", "forge",
           "rpg_forge", "engine", "pixal3d", "trellis2", "console", "win64", "foundation", "stable", "steam", "steamapps",
           "common", "uploads", "downloads", "outputs", "inputs", "characters", "props", "things", "people", "tries",
           "stool", "folding"}       # ordinary nouns a test thing's file name happens to hold (as "chair" is): the
#                                      Connect page's own test picture is a stool, and a warp is "never folding"

# Findings that are there on purpose, each with its reason (build P, P0.9). A file's finding is let through only when
# both the file and the words of the finding match; anything else in that file is still found.
ALLOWED_ON_PURPOSE = [
    ("tests/test_phase0.py", "an attribution or session line",
     "the commit check's own fixture: a message with an attribution line, which the check must refuse"),
]


def tracked() -> list[Path]:
    out = []
    for args in (["ls-files", "-z"], ["ls-files", "-z", "--others", "--exclude-standard"]):
        r = subprocess.run(["git", *args], capture_output=True, cwd=str(ROOT))
        out += [ROOT / x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]
    return sorted({p for p in out if p.is_file()})


def private_words() -> set[str]:
    """Distinctive pieces of the paths and file names in this computer's own settings (local\\*.json)."""
    words: set[str] = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and re.match(r"^(?:[A-Za-z]:[\\/]|\\\\|/[A-Za-z])", v):
            for part in re.split(r"[\\/]", v):
                stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", part)
                for w in re.split(r"[^A-Za-z0-9]+", stem):
                    if len(w) >= 4 and w.lower() not in GENERIC and not w.isdigit():
                        words.add(w.lower())
    for f in (ROOT / "local").glob("*.json"):
        try:
            walk(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return words


def check_text(text: str, words: set[str]) -> list[str]:
    found = []
    for m in DRIVE.finditer(text):
        first = m.group(2).strip().lower()
        if first in ALLOWED_DRIVE or first.startswith(("%", "<", "...", "$")):
            continue
        found.append(f"a path on a computer: {m.group(0)[:80]}")
    for m in USERS.finditer(text):
        if m.group(1).lower() not in ALLOWED_USERS:
            found.append(f"a user folder: {m.group(0)[:80]}")
    for m in LAN.finditer(text):
        found.append(f"a private network address: {m.group(0)}")
    if words:
        for m in _words_re(frozenset(words)).finditer(text.lower()):
            found.append(f"a name from this computer's own settings: {m.group(1)}")
    return found


_cache: dict = {}


def _words_re(words: frozenset):
    if words not in _cache:
        alt = "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))
        _cache[words] = re.compile(r"(?<![a-z0-9])(" + alt + r")(?![a-z0-9])")
    return _cache[words]


COMMON_IN = 6     # a settings word found in more files than this is ordinary English (neck, world), not a name


def main(argv: list[str]) -> int:
    files = []
    for p in tracked():
        if p.suffix.lower() not in TEXT_EXT or p.stat().st_size > 3 * 2**20 or "vendor" in p.parts:
            continue                                   # vendored libraries are other people's text, as published
        try:
            files.append((p, p.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    words = private_words()
    common = {w for w in words if sum(1 for _, t in files if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])",
                                                                     t.lower())) > COMMON_IN}
    words -= common
    rows = []
    for p, text in files:
        lines = text.splitlines()
        rel = p.relative_to(ROOT).as_posix()
        for what in commit_check.problems("\n".join(lines)):        # the repository's own check, once a file
            w = what.split(": ", 1)[-1].lower() if "commit_words" in what else ""
            hits = [i for i, ln in enumerate(lines, 1) if w and re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])",
                                                                           ln.lower())] or [0]
            rows += [(rel, i, what) for i in hits]
        for i, line in enumerate(lines, 1):
            for what in check_text(line, words):
                rows.append((rel, i, what))
    seen, out, let = set(), [], []
    for r in rows:
        if r not in seen:
            seen.add(r)
            why = next((a[2] for a in ALLOWED_ON_PURPOSE if r[0] == a[0] and a[1] in r[2]), "")
            if why:
                let.append(f"{r[0]}:{r[1]}: {r[2]} (there on purpose: {why})")
                continue
            out.append(f"{r[0]}:{r[1]}: {r[2]}")
    rows = [r for r in rows if not any(r[0] == a[0] and a[1] in r[2] for a in ALLOWED_ON_PURPOSE)]
    text = "\n".join(out) or "Clean: no names and no private paths in any file git would push."
    rep = argv[argv.index("--report") + 1] if "--report" in argv else ""
    if rep:
        Path(rep).write_text(text + "\n", encoding="utf-8")
    print(text)
    for line in let:
        print("allowed: " + line)
    print(f"\n{len(out)} finding(s) in {len({r[0] for r in rows})} file(s); {len(words)} distinctive word(s) taken from "
          f"local\\*.json (not printed; {len(common)} more left out as ordinary words found in over {COMMON_IN} files).")
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
