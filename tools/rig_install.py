"""rig_install.bat: a second ComfyUI kept for rigging, with the ComfyUI-UniRig node pack (Make-It-Animatable and UniRig:
they put a skeleton and weights into a body), so that nothing installed for rigging can break the ComfyUI you make
pictures and models with. For anyone who wants Polysmith's `body.rig route=comfy` and has no rigging ComfyUI yet.

    python tools\\rig_install.py [--to <folder>] [--yes] [--dry-run] [--only a,b] [--skip a,b]
                                 [--comfy-version 0.44.0] [--torch-index <url>] [--python <python.exe>]

It carries the fixes another installer of the same pack learned the hard way (each is said where it is done):
  - the pack's isolated environment is told to use Python 3.11, whatever Python ComfyUI runs on: left alone it copies
    ComfyUI's (3.10 gives Blender 3.6 as the module, and the pack's nodes do not load on 3.6);
  - an isolated environment holding packages built for another Python is thrown away and built fresh (changing its
    Python in place left the old PyTorch build inside, which then cannot load);
  - every cache, the pixi program, the environment and temporary files are moved off the system drive and out of the
    user profile (left alone the pack's installer puts gigabytes in %LOCALAPPDATA% and the profile);
  - the node scan's whole error is printed when the rigging nodes are missing (it prints only its last ten lines).

Steps, each skipped when already done, so it is safe to run again after a failure:
  space      enough free disk on the folder's drive, git present, the folder not on the system drive or in a profile
  comfy      ComfyUI at a pinned version (git clone of its release tag)
  venv       its own Python environment
  torch      PyTorch for the graphics card (its own environment only; Polysmith's own never has PyTorch)
  reqs       ComfyUI's requirements
  pack       ComfyUI-UniRig at the commit that was read
  packreqs   the pack's requirements
  envpython  the isolated environment set to Python 3.11
  isolated   the pack's own install.py (the long step: Blender as a module, the GPU packages)
  smoke      start it once on the processor only, read what its nodes take, stop it
  connect    add it to Polysmith's settings as a connection (asks first; a copy of the settings is kept)

Nothing is downloaded until you say Y (or give --yes). Every line goes to logs\\runs\\<stamp>_rig_install\\output.log and
the short verdict to INSTALL_REPORT.txt beside it.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from polysmith import log, paths, settings  # noqa: E402

COMFY_REPO = "https://github.com/comfyanonymous/ComfyUI"
COMFY_VERSION = "0.44.0"                    # its own TRELLIS.2 nodes need 0.34.0 or later; this one is known to work
PACK_REPO = "https://github.com/PozzettiAndrea/ComfyUI-UniRig.git"
PACK_COMMIT = "69ee59dc459d2da7cb0291930c1f944886c31d7c"     # pack version 1.6.7: the code that was read
ENV_PYTHON = "3.11"                        # Blender 4.2 LTS to 5.0, as Python modules, are built for 3.11
MIN_BLENDER = (4, 2)
TORCH = {"torch": "2.11.0", "torchvision": "0.26.0", "torchaudio": "2.11.0", "tag": "cu128"}
NEED_FREE_GB = 40
FIRST_PORT = 8189
STEPS = ["space", "comfy", "venv", "torch", "reqs", "pack", "packreqs", "envpython", "isolated", "smoke", "connect"]
NEED_NODES = {"MIAAutoRig", "UniRigAutoRig", "UniRigLoadMesh"}
WIN = sys.platform == "win32"

DRY = False
YES = False
R = None                  # the run (polysmith.log), set in main
results: list[dict] = []


class Place:
    def __init__(self, folder: Path):
        self.rig = folder
        self.home = folder / "_home"          # its stand-in home folder (caches, pixi, temporary files)
        self.envs = folder / "ce"             # the pack's isolated environments
        self.pack = folder / "custom_nodes" / "ComfyUI-UniRig"
        self.python = folder / "venv" / ("Scripts/python.exe" if WIN else "bin/python")
        self.port = None

    def env(self, extra: dict | None = None) -> dict:
        cache = self.home / "cache"
        e = dict(os.environ)
        e.update({
            "COMFY_ENV_ROOT": str(self.envs), "USERPROFILE": str(self.home), "HOME": str(self.home),
            "APPDATA": str(self.home / "AppData" / "Roaming"), "LOCALAPPDATA": str(self.home / "AppData" / "Local"),
            "TEMP": str(self.home / "tmp"), "TMP": str(self.home / "tmp"), "PIXI_HOME": str(self.home / ".pixi"),
            "PIXI_CACHE_DIR": str(cache / "pixi"), "RATTLER_CACHE_DIR": str(cache / "rattler"),
            "UV_CACHE_DIR": str(cache / "uv"), "PIP_CACHE_DIR": str(cache / "pip"), "HF_HOME": str(cache / "huggingface"),
            "TORCH_HOME": str(cache / "torch"), "XDG_CACHE_HOME": str(cache),
            "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        })
        for k in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX", "CONDA_DEFAULT_ENV"):
            e.pop(k, None)                    # nothing of Polysmith's own environment leaks in
        own = str(self.python.parent)
        mine = str((paths.local() / "venv" / ("Scripts" if WIN else "bin")).resolve()).lower()
        kept = [p for p in e.get("PATH", "").split(os.pathsep) if p and str(Path(p)).lower() != mine and p != own]
        e["PATH"] = os.pathsep.join([own] + kept)
        if not DRY:
            for k in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "PIXI_HOME", "PIXI_CACHE_DIR", "RATTLER_CACHE_DIR",
                      "UV_CACHE_DIR", "PIP_CACHE_DIR", "HF_HOME", "TORCH_HOME", "COMFY_ENV_ROOT"):
                Path(e[k]).mkdir(parents=True, exist_ok=True)
        if extra:
            e.update(extra)
        return e


def say(text: str = "") -> None:
    R.say(text) if R else print(text, flush=True)


def run(cmd: list, cwd: Path | None = None, env: dict | None = None, timeout: int = 3600) -> tuple[int, list[str]]:
    cmd = [str(c) for c in cmd]
    say("$ " + " ".join(cmd) + (f"      [in {cwd}]" if cwd else ""))
    if DRY:
        return 0, []
    tail: collections.deque = collections.deque(maxlen=60)
    try:
        p = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", bufsize=1)
    except OSError as e:
        say(f"    could not start: {e}")
        return 127, [str(e)]
    timed_out = []
    killer = threading.Timer(timeout, lambda: (timed_out.append(1), stop(p)))
    killer.daemon = True
    killer.start()
    try:
        for line in p.stdout:
            for part in line.rstrip("\r\n").split("\r"):          # progress bars redraw with carriage returns
                part = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", part).rstrip()
                if part:
                    tail.append(part)
                    say("    " + part)
        p.wait()
    finally:
        killer.cancel()
    if timed_out:
        say(f"    STOPPED: it ran longer than {timeout // 60} minutes")
        return 124, list(tail)
    return p.returncode, list(tail)


def ask(cmd: list, env: dict | None = None, cwd: Path | None = None) -> str:
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def stop(p: subprocess.Popen) -> None:
    if p.poll() is not None:
        return
    if WIN:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        p.terminate()
    try:
        p.wait(timeout=30)
    except Exception:  # noqa: BLE001
        p.kill()


def marker(P: Place, name: str, content: str = "") -> Path:
    return P.home / "steps" / (name + "." + hashlib.sha1(content.encode("utf-8")).hexdigest()[:10] + ".ok")


def mark(path: Path) -> None:
    if not DRY:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")


def yes(question: str) -> bool:
    if YES:
        say(question + " Y (given --yes)")
        return True
    try:
        a = input(question + " [Y/N] ").strip().lower()
    except EOFError:
        a = ""
    say(f"{question} -> {a or 'no answer'}")
    return a in ("y", "yes")


def free_port() -> int:
    for p in range(FIRST_PORT, FIRST_PORT + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise OSError("no free port from 8189")


def is_up(url: str, timeout: float = 5.0) -> bool:
    try:
        with urllib.request.urlopen(url + "/system_stats", timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------------------------------------------------- steps
def step_space(P: Place, a) -> tuple[bool, str]:
    if paths.on_system_drive_or_profile(P.rig):
        return False, (f"{P.rig} is on the system drive or in your user folder; give a folder on your work drive with "
                       "--to (rig_install.bat --to D:\\somewhere)")
    probe = P.rig.parent
    while not probe.exists() and probe != probe.parent:      # the nearest folder that exists, on the same drive
        probe = probe.parent
    free = shutil.disk_usage(probe).free / 2**30
    if free < NEED_FREE_GB:
        return False, f"only {free:.0f} GB free on that drive; this wants {NEED_FREE_GB} GB to be safe"
    if not shutil.which("git"):
        return False, "git is not installed (https://git-scm.com/downloads); install it and run this again"
    return True, f"{free:.0f} GB free; git found"


def step_comfy(P: Place, a) -> tuple[bool, str]:
    if (P.rig / "main.py").exists():
        return True, "already there"
    if P.rig.exists() and any(P.rig.iterdir()) and not DRY:
        aside = P.rig.with_name(f"{P.rig.name}_incomplete_{time.strftime('%Y%m%d_%H%M%S')}")
        P.rig.rename(aside)                   # moved aside, never deleted
        say(f"    an unfinished folder was moved aside to {aside.name}")
    code, _ = run(["git", "-c", "advice.detachedHead=false", "clone", "--depth", "1", "--branch", "v" + a["comfy_version"],
                   COMFY_REPO, P.rig], timeout=1800)
    return code == 0, f"ComfyUI v{a['comfy_version']}" if code == 0 else "git clone failed"


def step_venv(P: Place, a) -> tuple[bool, str]:
    if P.python.exists():
        return True, "already there"
    base = Path(a["python"])
    code, _ = run([base, "-m", "venv", P.rig / "venv"], timeout=900)
    if code != 0:
        return False, f"could not make the environment with {base}"
    code, _ = run([P.python, "-m", "pip", "install", "--upgrade", "pip"], env=P.env(), timeout=900)
    return code == 0, f"made with {base}"


def torch_now(P: Place) -> str:
    return ask([P.python, "-c", "import torch; print(torch.__version__)"], env=P.env()) if P.python.exists() else ""


def step_torch(P: Place, a) -> tuple[bool, str]:
    t = TORCH
    want = f"{t['torch']}+{t['tag']}"
    have = torch_now(P)
    if have and (have == want or a["torch_index"]):
        return True, f"already there ({have})"
    index = a["torch_index"] or f"https://download.pytorch.org/whl/{t['tag']}"
    code, _ = run([P.python, "-m", "pip", "install", f"torch=={t['torch']}", f"torchvision=={t['torchvision']}",
                   f"torchaudio=={t['torchaudio']}", "--index-url", index], env=P.env(), timeout=7200)
    have = torch_now(P) if not DRY else want
    return code == 0 and bool(have), f"PyTorch {have}" if code == 0 else ("pip could not install PyTorch; an older card may "
                                                                         "need another build: --torch-index <url>")


def step_reqs(P: Place, a) -> tuple[bool, str]:
    req = P.rig / "requirements.txt"
    done = marker(P, "comfy_requirements", req.read_text(encoding="utf-8") if req.exists() else "")
    if done.exists():
        return True, "already there"
    code, _ = run([P.python, "-m", "pip", "install", "-r", req], cwd=P.rig, env=P.env(), timeout=7200)
    if code == 0:
        mark(done)
    return code == 0, "installed" if code == 0 else "pip failed on ComfyUI's requirements"


def step_pack(P: Place, a) -> tuple[bool, str]:
    if not (P.pack / "nodes").exists():
        code, _ = run(["git", "clone", PACK_REPO, P.pack], timeout=1800)
        if code != 0:
            return False, "git clone of the node pack failed"
    head = ask(["git", "-C", P.pack, "rev-parse", "HEAD"])
    if head != PACK_COMMIT:
        code, _ = run(["git", "-C", P.pack, "-c", "advice.detachedHead=false", "checkout", PACK_COMMIT], timeout=600)
        if code != 0:
            run(["git", "-C", P.pack, "fetch", "origin"], timeout=1800)
            code, _ = run(["git", "-C", P.pack, "-c", "advice.detachedHead=false", "checkout", PACK_COMMIT], timeout=600)
        if code != 0:
            return False, f"could not check out {PACK_COMMIT[:10]}"
    return True, f"ComfyUI-UniRig at {PACK_COMMIT[:10]}"


def step_packreqs(P: Place, a) -> tuple[bool, str]:
    req = P.pack / "requirements.txt"
    done = marker(P, "pack_requirements", req.read_text(encoding="utf-8") if req.exists() else "")
    if done.exists():
        return True, "already there"
    before = torch_now(P)
    code, _ = run([P.python, "-m", "pip", "install", "-r", req, "--upgrade"], cwd=P.pack, env=P.env(), timeout=3600)
    after = torch_now(P)
    note = "installed"
    if before and after != before:
        note = f"installed - WARNING: PyTorch changed from {before} to {after or 'not importable'}"
        say("    " + note)
    if code == 0:
        mark(done)
    return code == 0, note if code == 0 else "pip failed on the pack's requirements"


def env_toml(P: Place) -> Path:
    return P.pack / "nodes" / "comfy-env.toml"


def step_envpython(P: Place, a) -> tuple[bool, str]:
    """Fix 1: pin the isolated environment's Python in the pack's own comfy-env.toml (its top-level `python` key)."""
    path = env_toml(P)
    if not path.exists():
        return DRY, "the pack's nodes\\comfy-env.toml is not there"
    text = path.read_text(encoding="utf-8")
    head = text.split("\n[", 1)[0] if not text.startswith("[") else ""
    m = re.search(r'(?m)^python\s*=\s*"([^"]+)"', head)
    if m and m.group(1) == ENV_PYTHON:
        return True, f"already Python {ENV_PYTHON}"
    if m:
        text = re.sub(r'(?m)^python\s*=\s*"[^"]+"[^\n]*\n', "", text, count=1)
    note = ("# Added by Polysmith's rig_install: the isolated environment's own Python. Without this line it copies\n"
            "# ComfyUI's Python; on 3.10 that means Blender 3.6 as the module, which this pack's nodes do not load on.\n")
    if not DRY:
        path.write_text(note + f'python = "{ENV_PYTHON}"\n\n' + text, encoding="utf-8")
    return True, f"isolated environment set to Python {ENV_PYTHON} (was: {m.group(1) if m else 'the same as ComfyUI'})"


def env_dirs(P: Place) -> list[Path]:
    return [p for p in (P.envs / "envs").glob("*/.pixi/envs/default") if p.is_dir()]


def env_versions(P: Place) -> dict:
    out = {}
    for meta in (P.envs / "envs").glob("*/.pixi/envs/default/conda-meta"):
        for name in ("python", "bpy"):
            for f in meta.glob(name + "-[0-9]*.json"):
                out[name] = f.name[len(name) + 1:].split("-")[0]
    return out


def stale_packages(P: Place) -> dict:
    """Fix 2: packages in an isolated environment built for another Python than the environment's own (a wheel records
    what it was built for in <name>.dist-info/WHEEL, "Tag: cp310-cp310-win_amd64")."""
    out: dict[str, str] = {}
    for env in env_dirs(P):
        py = None
        for f in (env / "conda-meta").glob("python-3.*.json"):
            m = re.match(r"python-3\.(\d+)\.", f.name)
            py = f"cp3{m.group(1)}" if m else py
        if not py:
            continue
        for sp in [env / "Lib" / "site-packages"] + list(env.glob("lib/python3.*/site-packages")):
            if not sp.is_dir():
                continue
            for wheel in sp.glob("*.dist-info/WHEEL"):
                try:
                    tags = re.findall(r"(?m)^Tag:\s*(\S+)", wheel.read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    continue
                built = {t.split("-")[1] for t in tags if t.count("-") >= 2 and re.fullmatch(r"cp3\d+t?", t.split("-")[1])}
                if built and py not in built:
                    out[wheel.parent.name[:-len(".dist-info")]] = f"{sorted(built)[0]} in a {py} environment"
    return out


def set_aside_envs(P: Place) -> None:
    """The stale environments are this installer's own build, minutes old: moved aside (never deleted) so the next
    install builds them from nothing, from the caches on this drive."""
    for env in env_dirs(P):
        aside = env.with_name(f"default_stale_{time.strftime('%H%M%S')}")
        env.rename(aside)
        say(f"    the old environment was moved aside to {aside} (you may delete it by hand)")
    stamp = P.envs / "install.hash"          # without this the pack's installer says "nothing changed" and skips
    if stamp.exists():
        stamp.rename(stamp.with_name(f"install.hash.old_{time.strftime('%H%M%S')}"))


def step_isolated(P: Place, a) -> tuple[bool, str]:
    toml_text = env_toml(P).read_text(encoding="utf-8") if env_toml(P).exists() else ""
    done = marker(P, "isolated_env", PACK_COMMIT + toml_text)
    stale = {} if DRY else stale_packages(P)
    if done.exists() and not stale:
        return True, "already there"
    if stale:
        say(f"    {len(stale)} package(s) in the environment were built for another Python: "
            + ", ".join(f"{k} ({v})" for k, v in sorted(stale.items())[:8]))
        set_aside_envs(P)
    say("    The long step: it downloads pixi, Blender as a Python module and the graphics card's packages.")
    code, _ = run([P.python, "install.py"], cwd=P.pack, env=P.env({"COMFY_ENV_DEBUG_INSTALL": "1"}), timeout=4 * 3600)
    envs = sorted(p.name for p in (P.envs / "envs").glob("*") if (p / ".pixi" / "envs" / "default").is_dir())
    if DRY:
        return True, "dry run"
    if code != 0 or not envs:
        return False, "the pack's install.py failed" if code else "it ended without making an environment"
    v = env_versions(P)
    try:
        blender = tuple(int(x) for x in v.get("bpy", "0.0").split(".")[:2])
    except ValueError:
        blender = (0, 0)
    if blender < MIN_BLENDER:
        return False, f"the environment got Blender {v.get('bpy', '?')}; the pack needs 4.2 or later (Python {v.get('python')})"
    stale = stale_packages(P)
    if stale:
        return False, "after a fresh build these are still for another Python: " + ", ".join(sorted(stale)[:8])
    mark(done)
    return True, f"{', '.join(envs)}: Python {v.get('python', '?')}, Blender {v.get('bpy', '?')}"


def step_smoke(P: Place, a) -> tuple[bool, str]:
    if DRY:
        return True, "dry run"
    P.port = free_port()
    url = f"http://127.0.0.1:{P.port}"
    log_path = R.folder / "comfy_first_start.log"
    say(f"    starting the rigging ComfyUI on the processor only, on {url}; its console goes to {log_path}")
    cmd = [str(P.python), "main.py", "--listen", "127.0.0.1", "--port", str(P.port), "--disable-auto-launch", "--cpu"]
    lf = open(log_path, "a", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, cwd=str(P.rig), env=P.env({"COMFY_ENV_DEBUG_META": "1", "COMFY_ENV_DEBUG_STACKTRACE": "1"}),
                            stdout=lf, stderr=subprocess.STDOUT, creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if WIN else 0))
    info: dict = {}
    try:
        t0 = time.time()
        while time.time() - t0 < 25 * 60:
            if proc.poll() is not None:
                return False, f"ComfyUI stopped by itself (exit {proc.returncode}); read {log_path}"
            if is_up(url):
                break
            time.sleep(5)
        else:
            return False, "ComfyUI did not answer within 25 minutes"
        with urllib.request.urlopen(url + "/object_info", timeout=300) as r:
            info = json.loads(r.read().decode("utf-8"))
        (R.folder / "object_info_names.txt").write_text("\n".join(sorted(info)), encoding="utf-8")
    finally:
        stop(proc)
        lf.close()
    missing = sorted(NEED_NODES - set(info))
    if missing:
        text = log_path.read_text(encoding="utf-8", errors="replace")
        scan = [ln for ln in text.splitlines() if ln.startswith("[comfy-env]")]
        errors = [k for k, ln in enumerate(scan) if "Traceback" in ln or "Error" in ln]
        if errors:                            # fix 4: the whole of what the node scan said, not its last ten lines
            say("    what the node scan said:")
            for ln in scan[max(errors[0] - 3, 0):errors[0] + 45]:
                say("      " + ln[:300])
        return False, f"it starts ({len(info)} kinds of node) but these rigging nodes are missing: {', '.join(missing)}"
    return True, f"{len(info)} kinds of node; the rigging nodes are there"


def step_connect(P: Place, a) -> tuple[bool, str]:
    s = settings.load()
    have = [c for c in s.get("connections") or [] if Path(c.get("folder") or "_").resolve() == P.rig.resolve()]
    if have:
        return True, f"already a connection: {have[0]['name']} ({have[0]['url']})"
    port = P.port or free_port()
    url = f"http://127.0.0.1:{port}"
    if not yes(f"Add it to Polysmith's settings as the connection 'rigging' at {url}? A copy of the settings is kept."):
        return True, ("not added; to add it later: the window's Connect page, address " + url + ", folder " + str(P.rig))
    if DRY:
        return True, "dry run"
    start = [str(P.python), "main.py", "--listen", "127.0.0.1", "--port", str(port), "--disable-auto-launch"]
    c = settings.normal_connection({"name": "rigging", "url": url, "folder": str(P.rig), "start_command": start,
                                    "holds_card_while_up": True})
    s["connections"] = list(s.get("connections") or []) + [c]
    hist = paths.ensure(paths.local() / "settings_history")
    if settings.file().exists():
        (hist / f"settings_{time.strftime('%Y%m%d-%H%M%S')}.json").write_bytes(settings.file().read_bytes())
    settings.save(s)
    return True, f"added as 'rigging' at {url} (it holds the card while it is up; start it with rig_start in its folder)"


FUNCS = {n: globals()["step_" + n] for n in STEPS}


def write_starter(P: Place) -> None:
    """A .bat in the rigging ComfyUI's folder that starts it with its own environment (nothing on the system drive)."""
    if DRY or not WIN or not P.python.exists():
        return
    port = P.port or FIRST_PORT
    env = P.env()
    lines = ["@echo off", "rem Starts the rigging ComfyUI that Polysmith's rig_install.bat made. Close this window to stop it.",
             f'cd /d "{P.rig}"']
    for k in ("COMFY_ENV_ROOT", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "PIXI_HOME", "PIXI_CACHE_DIR",
              "RATTLER_CACHE_DIR", "UV_CACHE_DIR", "PIP_CACHE_DIR", "HF_HOME", "TORCH_HOME", "XDG_CACHE_HOME"):
        lines.append(f'set "{k}={env[k]}"')
    lines += ['set "PYTHONNOUSERSITE=1"', 'set "PYTHONUTF8=1"',
              f'"{P.python}" main.py --listen 127.0.0.1 --port {port} --disable-auto-launch', "pause"]
    (P.rig / "rig_start.bat").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    global DRY, YES, R
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    opt = {"--to": "", "--skip": "", "--only": "", "--torch-index": "", "--comfy-version": COMFY_VERSION, "--python": ""}
    for k in list(opt):
        if k in argv and argv.index(k) + 1 < len(argv):
            opt[k] = argv[argv.index(k) + 1]
    DRY, YES = "--dry-run" in argv, "--yes" in argv
    paths.apply_env()
    folder = Path(opt["--to"]).resolve() if opt["--to"] else paths.local() / "rig" / "ComfyUI"
    P = Place(folder)
    base_py = opt["--python"] or str(Path(sys.base_prefix) / ("python.exe" if WIN else "bin/python3"))
    skip = {s for s in opt["--skip"].split(",") if s}
    only = {s for s in opt["--only"].split(",") if s}
    with log.run("rig_install", argv, who="rig_install.bat", echo=True) as run_:
        R = run_
        say(f"Rigging ComfyUI install{' (DRY RUN)' if DRY else ''}: {folder}")
        say(f"ComfyUI v{opt['--comfy-version']}, PyTorch {TORCH['torch']}+{TORCH['tag']}, ComfyUI-UniRig {PACK_COMMIT[:10]}, "
            f"its environment's Python made from {base_py}")
        say("Everything it downloads, builds and caches stays in that folder: nothing on the system drive or in your profile.")
        if not DRY and not (P.rig / "main.py").exists():
            say("")
            say("This downloads about 15 to 25 GB (ComfyUI, PyTorch, the node pack, Blender as a module and its packages)")
            say("and takes 20 to 60 minutes. It sends nothing to your graphics card while it installs.")
            if not yes("Go ahead and download?"):
                say("Nothing was downloaded.")
                run_.result({"ok": False, "status": "not asked to go ahead"})
                return 2
        a = {"comfy_version": opt["--comfy-version"], "torch_index": opt["--torch-index"], "python": base_py}
        t_all, failed = time.time(), None
        for name in STEPS:
            if name in skip or (only and name not in only):
                results.append({"step": name, "ok": None, "note": "not asked for", "seconds": 0})
                continue
            say("")
            say(f"---- {name} ----")
            t0 = time.time()
            try:
                ok, note = FUNCS[name](P, a)
            except Exception as e:  # noqa: BLE001 - a step never takes the report down with it
                import traceback
                for ln in traceback.format_exc().splitlines():
                    say("    " + ln)
                ok, note = False, f"{type(e).__name__}: {e}"
            results.append({"step": name, "ok": ok, "note": note, "seconds": round(time.time() - t0)})
            say(f"---- {name}: {'OK' if ok else 'FAILED'} - {note} ({time.time() - t0:.0f} s)")
            if not ok:
                failed = name
                break
        write_starter(P)
        lines = [f"Rigging ComfyUI install, {time.strftime('%Y-%m-%d %H:%M')}: "
                 + ("ALL STEPS OK" if not failed else f"STOPPED AT '{failed}'") + f"  ({(time.time() - t_all) / 60:.0f} min)", ""]
        for r in results:
            state = {True: "ok    ", False: "FAILED", None: "-     "}[r["ok"]]
            lines.append(f"  {state} {r['step']:<9} {r['note']}" + (f"  ({r['seconds']} s)" if r["seconds"] else ""))
        lines += ["", f"Folder: {folder}", f"Full log: {run_.folder / 'output.log'}",
                  "Safe to run again: finished steps are skipped."]
        if not DRY:
            (run_.folder / "INSTALL_REPORT.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        say("")
        for ln in lines:
            say(ln)
        run_.result({"ok": not failed, "failed_at": failed, "results": results, "folder": str(folder)})
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
