#!/usr/bin/env bash
# Usage: bash render_demos.sh out
set -euo pipefail
d=${1:-out}
# Keep the treatment mild. No denoising or reference-voice conversion.
eq='highpass=f=65,equalizer=f=3250:t=o:w=1:g=-1.8'
f() { ffmpeg -nostdin -hide_banner -loglevel error -y "$@"; }
for entry in 'gallia:gallia-v1' 'iliad:iliad-dry'; do
  name=${entry%:*}; input=${entry#*:}
  # Match playback levels without mixing dynamics into the A/B variable.
  for mode in dry mild; do
    af=anull
    if [ "$mode" = mild ]; then af=$eq; fi
    mean=$(ffmpeg -nostdin -hide_banner -i "$d/$input.wav" -af "$af,volumedetect" -f null - 2>&1 | awk '/mean_volume:/ {print $(NF-1)}')
    peak=$(ffmpeg -nostdin -hide_banner -i "$d/$input.wav" -af "$af,volumedetect" -f null - 2>&1 | awk '/max_volume:/ {print $(NF-1)}')
    gain=$(awk -v m="$mean" -v p="$peak" 'BEGIN{g=-21-m; if (p+g>-2) g=-2-p; print g}')
    f -i "$d/$input.wav" -af "$af,volume=${gain}dB" -ar 24000 -ac 1 -c:a pcm_s24le "$d/$name-$mode-matched.wav"
  done
  f -i "$d/$name-mild-matched.wav" -c:a libmp3lame -b:a 128k "$d/$name-normal.mp3"
  f -i "$d/$name-mild-matched.wav" -af 'atempo=0.80' -c:a libmp3lame -b:a 128k "$d/$name-slow.mp3"
done
f -i "$d/gallia-dry-matched.wav" -f lavfi -t 0.60 -i 'anullsrc=r=24000:cl=mono' -i "$d/gallia-mild-matched.wav" -filter_complex 'concat=n=3:v=0:a=1' -c:a libmp3lame -b:a 128k "$d/gallia-before-after.mp3"
