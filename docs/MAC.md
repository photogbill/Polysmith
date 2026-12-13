# Polysmith on a Mac (notes; not yet tried on one)

Polysmith is built Windows first, and no design choice in it rules out a Mac (rule 11 of the plan). Nobody has run it on
a Mac yet: everything below is how it is meant to work there, and each part is marked with what is known.

## What is the same

- **The service, the window and the connector** are Python and a web page. Paths are built with the platform's own
  separators, the window listens on 127.0.0.1, and nothing in them assumes Windows.
- **Blender** is looked for at `/Applications/Blender.app/Contents/MacOS/Blender` as well as on `PATH`; **Godot** at
  `/Applications/Godot.app/Contents/MacOS/Godot`. Either can be set in the window's Settings.
- **ComfyUI** is reached only by its address, so a ComfyUI on the Mac (the Desktop app answers on `127.0.0.1:8000`) or
  on another computer works the same way.
- **Everything Polysmith writes** stays inside its own folder, as on Windows.

## What is different

- **The .bat files have no Mac twins yet.** Each one runs a single Python command; on a Mac run the same command in
  Terminal from Polysmith's folder:

  | Windows | On a Mac |
  |---|---|
  | `install.bat` | `python3 -m venv local/venv && local/venv/bin/python -m polysmith.install` |
  | `fetch.bat` | `local/venv/bin/python -m polysmith fetch all` |
  | `doctor.bat` | `local/venv/bin/python -m polysmith doctor` |
  | `polysmith.bat` | `local/venv/bin/python -m polysmith window` |
  | `rig_install.bat` | `local/venv/bin/python tools/rig_install.py` (see below) |
  | any operation | `local/venv/bin/python -m polysmith op <operation> '<input as JSON>' --who <your name>` |

  Before them, point the caches inside Polysmith's folder as `tools\env.bat` does on Windows:
  `export PIP_CACHE_DIR=$PWD/local/cache/pip HF_HOME=$PWD/local/cache/huggingface TMPDIR=$PWD/local/tmp`.
- **The gate** draws with the engine's Forward+ renderer, which on a Mac runs through Vulkan on Metal (or the engine's own
  Metal back end in recent versions). Untested: if the gate's stills come out blank, say so in an issue.
- **Dem Bones** (baked cloth) is built by `build_dembones.bat` with Visual Studio's compiler or MinGW. On a Mac the same
  source builds with Apple's clang; the command is not written yet.
- **The connector**: `mcp_setup.bat` makes a small environment of its own (`local/venv_mcp`) and then runs
  `python -m polysmith.connector.claude_settings`, which already looks for the desktop app's settings file at
  `~/Library/Application Support/Claude/claude_desktop_config.json` on a Mac and changes it only on Y, keeping a copy.
  On a Mac make that environment by hand first: `local/venv/bin/python -m venv local/venv_mcp` and
  `local/venv_mcp/bin/python -m pip install -r requirements-mcp.txt`.
- **A rigging ComfyUI**: the rigging node pack builds GPU packages for NVIDIA cards. On a Mac, rig in any tool and bring
  the rigged model in (`body.rig` with `route: file`).
- **Image to 3D on Apple silicon**: ComfyUI's own TRELLIS.2 and Pixal3D nodes are proven here only on a 16 GB NVIDIA card.
  Whether they run on a Mac's GPU, and at what setting, is untested.
