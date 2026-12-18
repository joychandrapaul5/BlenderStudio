#!/usr/bin/env bash
# Usage: make_video.sh <frames_dir> <out.mp4> [start_frame] [end_frame]
# Encodes f_####.png at 24 fps, adds the trimmed Liam voiceover (cut to the same time window),
# burns in the captions from timing/timing.srt, and applies a light film look (vignette + grain).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FR="$1"; OUT="$2"; S="${3:-1}"; E="${4:-}"
T0=$(python3 -c "print(($S-1)/24)")
N_ARG=""; [ -n "$E" ] && N_ARG="-frames:v $((E-S+1))"
DUR_ARG=""; [ -n "$E" ] && DUR_ARG="-t $(python3 -c "print(($E-$S+1)/24)")"
# captions shifted to the clip window
python3 - "$HERE/timing/timing.srt" "$T0" > "$FR/_cap.srt" <<'PY'
import re, sys
src, off = open(sys.argv[1]).read(), float(sys.argv[2])
def p(t): h, m, s = t.replace(",", ".").split(":"); return int(h) * 3600 + int(m) * 60 + float(s)
def f(x): x = max(0, x); return "%02d:%02d:%02d,%03d" % (x // 3600, x % 3600 // 60, int(x % 60), round((x % 1) * 1000) % 1000)
n = 1
for blk in src.strip().split("\n\n"):
    l = blk.split("\n"); a, b = [p(x) for x in l[1].split(" --> ")]
    if b <= off: continue
    print(n); print(f(a - off), "-->", f(b - off)); print("\n".join(l[2:])); print(); n += 1
PY
ffmpeg -y -v error -framerate 24 -start_number "$S" -i "$FR/f_%04d.png" -ss "$T0" $DUR_ARG -i "$HERE/audio/vo_trimmed.mp3" \
  -vf "vignette=PI/4.5,noise=alls=7:allf=t,subtitles=$FR/_cap.srt:force_style='FontName=DejaVu Sans,FontSize=15,Bold=1,Outline=2,Shadow=1,Alignment=2,MarginV=70'" \
  $N_ARG -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 160k -shortest "$OUT"
echo "wrote $OUT"
