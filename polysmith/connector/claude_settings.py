"""Put Polysmith in the Claude desktop app's settings file: the last step of mcp_setup.bat, and only on a yes. Copied from
RPG_Forge (forge/mcpserver/claude_settings.py).

    local\\venv_mcp\\Scripts\\python.exe -m polysmith.connector.claude_settings          asks first
    ... --show                    only shows the lines, changes nothing
    ... --after-extension         mcp_extension.bat's last step: offers to take the settings entry out

With yes: the settings file (claude_desktop_config.json) gets one entry, "polysmith", under "mcpServers"; every other
entry is kept exactly; a copy of the file as it was is kept beside it first. This is the one file outside Polysmith's
folder it ever writes, and only when asked. With no: the lines go on the clipboard (Windows) with where to paste them.
On a Microsoft Store install of the app, the settings entry may never be started (seen with RPG_Forge): the extension
way (mcp_extension.bat) is offered.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .server import config_block

NAME = "polysmith"


def settings_file() -> Path | None:
    cands: list[Path] = []
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            for pkg in sorted(Path(local, "Packages").glob("*Claude*")):
                cands.append(pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json")
        if os.environ.get("APPDATA"):
            cands.append(Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json")
    elif sys.platform == "darwin":
        cands.append(Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json")
    else:
        cands.append(Path.home() / ".config" / "Claude" / "claude_desktop_config.json")
    for c in cands:
        if c.exists():
            return c
    for c in cands:
        if c.parent.is_dir():
            return c
    return None


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def merge(path: Path, block: dict) -> tuple[str, Path | None]:
    data: dict = {}
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        data = json.loads(text) if text else {}
        if not isinstance(data, dict):
            raise ValueError("the settings file is not the shape expected; nothing was changed")
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError("\"mcpServers\" in the settings file is not the shape expected; nothing was changed")
    if servers.get(NAME) == block[NAME]:
        return "already there; nothing changed", None
    backup = None
    if path.exists():
        backup = path.with_name(f"claude_desktop_config.before-polysmith-{datetime.now():%Y%m%d-%H%M%S}.json")
        shutil.copyfile(path, backup)
    servers[NAME] = block[NAME]
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, data)
    return "added", backup


def is_store_install(path: Path | None) -> bool:
    if path is None:
        return False
    parts = [x.lower() for x in Path(path).parts]
    return any(a == "packages" and "claude" in b and c == "localcache" for a, b, c in zip(parts, parts[1:], parts[2:]))


def has_entry(path: Path | None) -> bool:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")) if path and Path(path).exists() else {}
        return isinstance(data, dict) and isinstance(data.get("mcpServers"), dict) and NAME in data["mcpServers"]
    except (OSError, ValueError):
        return False


def remove(path: Path) -> tuple[str, Path | None]:
    """Take the entry out (a copy of the file kept first); the entry itself is kept in the copy, so nothing is lost."""
    if not has_entry(path):
        return "not there; nothing changed", None
    data = json.loads(path.read_text(encoding="utf-8"))
    backup = path.with_name(f"claude_desktop_config.before-polysmith-removed-{datetime.now():%Y%m%d-%H%M%S}.json")
    shutil.copyfile(path, backup)
    del data["mcpServers"][NAME]
    _write(path, data)
    return "removed", backup


EXTENSION_WAY = ("If the app shows no Polysmith tools after a full quit and restart: run mcp_extension.bat. It makes the "
                 "connector an extension file and says where the app's Install button is.")


def after_extension(path: Path | None, ask=input) -> int:
    if not has_entry(path):
        print("The settings file has no polysmith entry: the extension is the only way in. Nothing to tidy.")
        return 0
    print(f"The settings file ({path}) also has a polysmith entry, from mcp_setup.bat. The extension carries the same name; "
          "once it is installed, the settings entry is not needed.")
    yes = str(ask("Take the settings entry out now? A copy of the file as it is now is kept beside it. [Y/N] ")).strip().lower()
    if not yes.startswith("y"):
        print("Left as it is.")
        return 0
    try:
        what, backup = remove(path)
    except (OSError, ValueError) as ex:
        print(f"Not changed: {ex}")
        return 0
    print(f"Done: {what}." + (f" The copy from before: {backup.name}" if backup else ""))
    return 0


def to_clipboard(text: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        subprocess.run(["clip"], input=text.encode("utf-16-le"), check=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def main(argv: list[str] | None = None, ask=input) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    block = config_block()
    entry = json.dumps(block, indent=2)
    inner = entry.strip()[1:-1].strip()
    path = settings_file()
    if "--after-extension" in argv:
        return after_extension(path, ask)
    print("The connector's entry for the Claude desktop app's settings:\n")
    print(entry + "\n")
    if "--show" in argv:
        return 0
    if path is not None:
        print(f"The app's settings file on this computer: {path}")
        if is_store_install(path):
            print("This is the Microsoft Store install of the app. That install has been seen to keep the entry and never "
                  "start the connector; the extension way (mcp_extension.bat) worked at once. You can say N here and go "
                  "straight to mcp_extension.bat.")
        yes = str(ask("Add Polysmith to it for you? A copy of the file as it is now is kept beside it. [Y/N] ")).strip().lower()
        if yes.startswith("y"):
            try:
                what, backup = merge(path, block)
            except (OSError, ValueError) as ex:
                print(f"\nNot changed: {ex}")
            else:
                print(f"\nDone: {what}." + (f" The copy from before: {backup.name}" if backup else ""))
                print("Now quit the app fully (right-click its icon by the clock -> Quit) and open it again. In a new chat "
                      "the assistant can use Polysmith's tools (polysmith_status first).")
                print(EXTENSION_WAY)
                return 0
    else:
        print("The app's settings file was not found on this computer (is the Claude desktop app installed?).")
    pasted = to_clipboard(inner)
    print(("\nThe lines are on the clipboard. " if pasted else "\nCopy the lines above. ") +
          "In the app: Settings -> Developer -> Edit Config opens the file. Paste them inside \"mcpServers\": { ... } "
          "(add a comma after the entry before it, if there is one), save, quit the app fully and open it again.")
    print(EXTENSION_WAY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
