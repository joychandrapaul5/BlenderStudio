#!/usr/bin/env bash
# Installs Blender 5.2 as the `bpy` PyPI module (the only Blender source reachable from the
# Claude Code Web sandbox: download.blender.org and extensions.blender.org are blocked there).
# Separate from setup_blender.sh, which installs the apt Blender build. Idempotent.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${VENV:-$ROOT/.venv52}"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install --quiet "bpy==${BPY_VERSION:-5.2.6}"
"$VENV/bin/python" -I -c "import bpy; print('bpy', bpy.app.version_string)"
# Note: never name a script inspect.py/json.py etc.; python -I still shadows stdlib from the script dir.
