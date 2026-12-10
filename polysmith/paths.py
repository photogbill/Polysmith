"""Where everything lives. Every folder Polysmith writes is inside its own folder (rule 7: nothing on C:\\ or in a
user-profile folder by default). `apply_env()` points every cache a library might use (pip, uv, Hugging Face,
matplotlib, the temporary folder) into local\\, so that is true even when Polysmith is started without a .bat.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = sys.platform == "win32"


def root() -> Path:
    return Path(os.environ.get("POLYSMITH_ROOT") or ROOT)


def local() -> Path:
    """Settings for this computer, its Python environment, caches, downloaded tools. Git-ignored."""
    return root() / "local"


def logs() -> Path:
    return root() / "logs"


def work() -> Path:
    return root() / "work"


def cache() -> Path:
    return local() / "cache"


def ensure(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


CACHE_VARS = {
    "PIP_CACHE_DIR": "pip",
    "UV_CACHE_DIR": "uv",
    "HF_HOME": "huggingface",
    "XDG_CACHE_HOME": "xdg",
    "MPLCONFIGDIR": "matplotlib",
    "PYTHONPYCACHEPREFIX": None,          # left alone: bytecode beside the code is inside the repository already
}


def env_for_children(base: dict | None = None) -> dict:
    """The environment every program Polysmith starts runs in: caches and temporary files under local\\."""
    e = dict(os.environ if base is None else base)
    c = cache()
    for var, sub in CACHE_VARS.items():
        if sub:
            e[var] = str(c / sub)
    tmp = local() / "tmp"
    e["TEMP"] = e["TMP"] = e["TMPDIR"] = str(tmp)
    e["PYTHONNOUSERSITE"] = "1"
    e["PYTHONIOENCODING"] = "utf-8"
    e["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return e


def apply_env() -> None:
    """Point this process's caches at local\\ and make the folders. Called once at start."""
    e = env_for_children()
    for k in list(CACHE_VARS) + ["TEMP", "TMP", "TMPDIR", "PYTHONNOUSERSITE"]:
        if k in e:
            os.environ[k] = e[k]
    for k in ("PIP_CACHE_DIR", "UV_CACHE_DIR", "HF_HOME", "XDG_CACHE_HOME", "MPLCONFIGDIR", "TEMP"):
        Path(os.environ[k]).mkdir(parents=True, exist_ok=True)
    import tempfile
    tempfile.tempdir = os.environ["TEMP"]


def outside_own_folder(p: Path) -> bool:
    """True for a path that is not inside Polysmith's folder (used to refuse writes there by default)."""
    try:
        Path(p).resolve().relative_to(root().resolve())
        return False
    except ValueError:
        return True


def on_system_drive_or_profile(p: Path) -> bool:
    """True for a path on the Windows system drive or under the user's profile: Polysmith never writes there."""
    s = str(Path(p).resolve()).lower()
    if WIN:
        sysdrive = (os.environ.get("SystemDrive") or "C:").lower()
        if s.startswith(sysdrive):
            return True
    home = str(Path.home()).lower()
    return bool(home) and s.startswith(home)
