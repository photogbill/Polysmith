"""Polysmith's connector as an extension file for an assistant's desktop app: the other way in, for an app that will not
start a connector named in its settings file. Copied from RPG_Forge (forge/mcpserver/bundle.py), where the settings-file
entry was never started by one install of the app and the extension started at once.

    local\\venv_mcp\\Scripts\\python.exe -m polysmith.connector.bundle      writes local\\mcp\\polysmith.mcpb

An extension file (.mcpb) is a zip with a manifest.json. Ours holds no Polysmith code: it says how to start the connector
that is already in this folder, with the same command, arguments and PYTHONPATH that mcp_setup.bat's self-test runs.
So the paths in it belong to this computer; the file is written under local\\ (never pushed) and made again on any other
computer with the same command. Nothing outside Polysmith's folder is written.
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

NAME = "polysmith"
VERSION = "0.1.0"
TOOLS = [
    ("polysmith_status", "Everything at a glance: the job queue, the card, ComfyUI, Blender, the gate, what waits for a look."),
    ("polysmith_search", "Finds the operation for what you want, with its exact input."),
    ("polysmith_call", "Runs one operation: op, input, who, dry_run, idempotency_key."),
    ("polysmith_job", "One job, with its first pictures."),
    ("polysmith_wait", "Waits up to 50 s for a job, then shows it."),
    ("polysmith_look", "A picture of an asset: view, shading, pose, stage."),
    ("polysmith_pictures", "Any picture in the work folder by path, downsized."),
]


def python_of(root: str, win: bool) -> str:
    return root.rstrip("\\/") + ("\\local\\venv_mcp\\Scripts\\python.exe" if win else "/local/venv_mcp/bin/python")


def manifest(root: str, win: bool) -> dict:
    return {
        "manifest_version": "0.3",
        "name": NAME,
        "display_name": "Polysmith",
        "version": VERSION,
        "description": "Make game-ready 3D characters and objects from a chat: take in, tidy, measure, look, mark, gate.",
        "long_description": ("Polysmith as a connector. An assistant can take a model in, tidy and measure it, look at it "
                             "in any shading, mark it, send it through the game-engine gate and roll any stage back. "
                             "It starts the connector in this computer's Polysmith folder (" + root + "); run "
                             "mcp_setup.bat there once first."),
        "author": {"name": "Polysmith"},
        "license": "GPL-3.0-or-later",
        "server": {
            "type": "python",
            "entry_point": "server/launch.py",
            "mcp_config": {"command": python_of(root, win), "args": ["-m", "polysmith.connector"],
                           "env": {"PYTHONPATH": root}},
        },
        "tools": [{"name": n, "description": d} for n, d in TOOLS],
        "compatibility": {"platforms": ["win32"] if win else ["darwin", "linux"]},
    }


def launcher(root: str) -> str:
    return ('"""Polysmith\'s connector, started from the folder this extension was made for (polysmith/connector/bundle.py).\n'
            'The extension\'s own settings start it directly (python -m polysmith.connector); this file does the same."""\n'
            "import os\nimport runpy\nimport sys\n\n"
            f"ROOT = {root!r}\n"
            "sys.path.insert(0, ROOT)\n"
            'os.environ.setdefault("PYTHONPATH", ROOT)\n'
            'runpy.run_module("polysmith.connector", run_name="__main__", alter_sys=True)\n')


def build(out: Path, root: str, win: bool) -> Path:
    """Made whole beside its place, then moved in, so a half-made file is never left."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest(root, win), indent=2))
        z.writestr("server/launch.py", launcher(root))
    with zipfile.ZipFile(tmp) as z:
        json.loads(z.read("manifest.json").decode("utf-8"))
        compile(z.read("server/launch.py").decode("utf-8"), "launch.py", "exec")
    tmp.replace(out)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    here = Path(__file__).resolve().parents[2]
    root, win = str(here), sys.platform == "win32"
    if "--root" in argv:
        root = argv[argv.index("--root") + 1]
        win = "--win" in argv or (":" in root[:3] and "--posix" not in argv)
    out = here / "local" / "mcp" / f"{NAME}.mcpb"
    py = python_of(root, win)
    if "--root" not in argv and not Path(py).exists():
        print(f"The connector's own Python is not there yet ({py}). Run mcp_setup.bat first.")
        return 1
    build(out, root, win)
    print(f"Made: {out}")
    print(f"It starts: {py} -m polysmith.connector   (PYTHONPATH={root})\n")
    print("To install it in the Claude desktop app:")
    print("  1. Settings -> Extensions (in newer layouts: Settings -> Desktop app -> Manage, beside Extensions).")
    print("  2. Advanced settings -> Extension Developer -> Install Extension...")
    print("  3. Pick this file: " + str(out))
    print("  4. Install. If its tools do not show, quit the app fully and open it again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
