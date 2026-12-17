#!/usr/bin/env bash
# Verifies Blender CLI, bpy module, FFmpeg, .blend creation, PNG sequence + MP4 rendering.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${OUT:-$ROOT/output/verify}"
VENV="$ROOT/.venv"
rm -rf "$OUT"; mkdir -p "$OUT/frames"
PASS=0; FAIL=0
check() { # name, command...
  local name="$1"; shift
  if "$@" >"$OUT/log_${name// /_}.txt" 2>&1; then echo "PASS  $name"; PASS=$((PASS+1));
  else echo "FAIL  $name  (see $OUT/log_${name// /_}.txt)"; FAIL=$((FAIL+1)); fi
}

# 1. Required test from the spec
echo "--- blender -b --python-expr ---"
blender -b --python-expr "import bpy; print(bpy.app.version_string)" 2>&1 | tail -3
check "blender CLI runs" blender -b --python-expr "import bpy; print(bpy.app.version_string)"

# 2. bpy as a Python module
check "bpy module imports" "$VENV/bin/python" -c "import bpy; print(bpy.app.version_string)"
"$VENV/bin/python" -c "import bpy; print('bpy module version:', bpy.app.version_string)" 2>/dev/null

# 3. FFmpeg
check "ffmpeg runs" ffmpeg -version

# 4. Scene script: create .blend + render PNG sequence (CPU, no GPU/display needed)
cat > "$OUT/scene.py" <<'PY'
import bpy, sys, os
out = sys.argv[sys.argv.index("--")+1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(size=2)
cube = bpy.context.object
cube.keyframe_insert("rotation_euler", frame=1)
cube.rotation_euler[2] = 3.14159
cube.keyframe_insert("rotation_euler", frame=12)
bpy.ops.object.light_add(type="SUN", location=(3, -3, 5))
bpy.ops.object.camera_add(location=(5, -5, 4), rotation=(1.0, 0, 0.8))
sc.camera = bpy.context.object
sc.frame_start, sc.frame_end = 1, 12
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 8
sc.cycles.use_denoising = False  # Ubuntu build has no OpenImageDenoise
sc.render.resolution_x, sc.render.resolution_y = 320, 180
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = os.path.join(out, "frames", "frame_")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "test.blend"))
bpy.ops.render.render(animation=True)
print("RENDER_OK")
PY
check "render PNG sequence + save .blend" blender -b --python "$OUT/scene.py" -- "$OUT"
check ".blend file exists" test -s "$OUT/test.blend"
check "12 PNG frames exist" bash -c "[ \$(ls '$OUT'/frames/*.png | wc -l) -eq 12 ]"

# 5. Encode MP4 from PNGs with FFmpeg
check "ffmpeg PNG->MP4" ffmpeg -y -framerate 12 -i "$OUT/frames/frame_%04d.png" -c:v libx264 -pix_fmt yuv420p "$OUT/test.mp4"
check "MP4 is valid (ffprobe, 12 frames)" bash -c "[ \$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 '$OUT/test.mp4') -eq 12 ]"

# 6. Blender-native MP4 output
cat > "$OUT/native_mp4.py" <<'PY'
import bpy, sys, os
out = sys.argv[sys.argv.index("--")+1]
bpy.ops.wm.open_mainfile(filepath=os.path.join(out, "test.blend"))
r = bpy.context.scene.render
r.image_settings.file_format = "FFMPEG"
r.ffmpeg.format = "MPEG4"
r.ffmpeg.codec = "H264"
r.filepath = os.path.join(out, "native_")
bpy.ops.render.render(animation=True)
PY
check "Blender-native MP4 render" blender -b --python "$OUT/native_mp4.py" -- "$OUT"
check "native MP4 is valid (ffprobe, 12 frames)" bash -c "f=\$(ls '$OUT'/native_*.mp4) && [ \$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 \"\$f\") -eq 12 ]"

echo; echo "Results: $PASS passed, $FAIL failed.  Artifacts: $OUT"
[ "$FAIL" -eq 0 ]
