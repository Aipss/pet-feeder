#!/usr/bin/env bash
# Usage: bash field.sh FIELD_session.zip NEW_OUTPUT [--installed]
set -eu
umask 077
here=$(cd "$(dirname "$0")" && pwd)
input=$1
out=$2
shift 2
if [ "$#" -gt 1 ] || { [ "$#" = 1 ] && [ "$1" != --installed ]; }; then exit 2; fi
python3 - "$input" "$out" <<'PY'
from pathlib import Path
import sys
p,o=map(lambda s:Path(s).resolve(),sys.argv[1:])
if o.is_relative_to(p):raise SystemExit('output inside input')
o.mkdir(exist_ok=False)
PY
if [ -f "$input" ]; then sha256sum "$input" >"$out/source.sha256"; fi
bash "$here/../vis03/analyze_w1.sh" "$input" -o "$out/replay" "$@"
python3 -B "$here/behavior_stats.py" "$out/replay/frames.csv" "$out/reports"
python3 -B "$here/analyze_latency.py" "$out/replay/frames.csv" "$out/latency"
if [ -f "$out/replay/B3.csv" ];then
 python3 -B "$here/behavior_stats.py" "$out/replay/B3.csv" "$out/online"
 python3 -B "$here/analyze_latency.py" "$out/replay/B3.csv" "$out/online_latency"
fi
python3 -B "$here/generate_figures.py" --input "$out/replay" --output "$out/figures"
