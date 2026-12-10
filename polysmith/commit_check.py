"""The repository is public and for anyone: a commit message may say only what Polysmith can now do.

    python -m polysmith.commit_check COMMIT_MESSAGE.txt      exit 0 when the message is fine, 1 when it is not

Refused: attribution or session lines (Co-Authored-By, Claude-Session, session links), and any word listed in
local\\commit_words.txt (git-ignored: one word or name per line, the people, games and places this computer's owner
keeps out of the public history). The list itself is never pushed.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import paths

ALWAYS = [r"co-authored-by\s*:", r"claude-session\s*:", r"claude\.ai/code/session", r"generated with \[?claude code"]


def words_file() -> Path:
    return paths.local() / "commit_words.txt"


def problems(text: str) -> list[str]:
    out = []
    low = text.lower()
    for pat in ALWAYS:
        if re.search(pat, low):
            out.append(f"an attribution or session line ({pat})")
    wf = words_file()
    if wf.exists():
        for w in wf.read_text(encoding="utf-8").splitlines():
            w = w.strip()
            if w and not w.startswith("#") and re.search(r"(?<![A-Za-z0-9])" + re.escape(w.lower()) + r"(?![A-Za-z0-9])", low):
                out.append(f"a word from local\\commit_words.txt: {w}")
    return out


MAX_FILE_MB = 50          # GitHub refuses files over 100 MB; keep well under it
MAX_PUSH_MB = 300


def staged_sizes() -> list[tuple[str, int]]:
    """(path, bytes) of every file added or changed in the index (git diff --cached)."""
    import subprocess
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=AM", "-z"], capture_output=True,
                         cwd=str(paths.root())).stdout.decode("utf-8", "replace")
    res = []
    for name in [x for x in out.split("\0") if x]:
        p = paths.root() / name
        if p.is_file():
            res.append((name, p.stat().st_size))
    return res


def check_staged() -> int:
    files = staged_sizes()
    big = [(n, s) for n, s in files if s > MAX_FILE_MB * 2**20]
    total = sum(s for _, s in files)
    if big or total > MAX_PUSH_MB * 2**20:
        print(f"Too big to push ({total / 2**20:.0f} MB in {len(files)} files):")
        for n, s in sorted(files, key=lambda x: -x[1])[:15]:
            print(f"  {s / 2**20:8.1f} MB  {n}")
        return 3
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--staged":
        return check_staged()
    if not argv:
        print(__doc__)
        return 2
    text = Path(argv[0]).read_text(encoding="utf-8", errors="replace")
    bad = problems(text)
    if bad:
        print("The commit message can't go into the public history as it is:")
        for b in bad:
            print("  -", b)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
