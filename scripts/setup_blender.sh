#!/usr/bin/env bash
# Installs Blender (CLI/background mode), Python bpy module, and FFmpeg in a Debian/Ubuntu cloud sandbox.
# Idempotent. Run as root (or with sudo available).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$ROOT/.venv"
BPY_VERSION="${BPY_VERSION:-}"   # empty = latest wheel that supports this Python

SUDO=""
if [ "$(id -u)" -ne 0 ]; then SUDO="sudo"; fi

echo "==> Environment"
. /etc/os-release; echo "OS: $PRETTY_NAME"; echo "CPUs: $(nproc)"; free -h | sed -n 2p
df -h "$ROOT" | tail -1; python3 --version

echo "==> Installing Blender (apt) for the 'blender' CLI"
if ! command -v blender >/dev/null 2>&1; then
  $SUDO apt-get update -qq
  DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y --no-install-recommends blender
else
  echo "blender already present: $(command -v blender)"
fi

echo "==> FFmpeg"
if ! command -v ffmpeg >/dev/null 2>&1; then
  DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y --no-install-recommends ffmpeg
else
  echo "ffmpeg already present: $(command -v ffmpeg)"
fi

echo "==> Python venv with bpy module (PyPI)"
if [ ! -x "$VENV/bin/python" ]; then python3 -m venv "$VENV"; fi
"$VENV/bin/pip" install --quiet --upgrade pip
if [ -n "$BPY_VERSION" ]; then
  "$VENV/bin/pip" install --quiet "bpy==$BPY_VERSION"
else
  "$VENV/bin/pip" install --quiet bpy
fi

echo "==> Done installing. Run scripts/verify_blender.sh to confirm."
