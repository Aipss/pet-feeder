#!/usr/bin/env bash
set -eu
d=$(cd "$(dirname "$0")" && pwd)
c=$d/../../firmware/petfeeder/components
tmp=$(mktemp -d)
trap 'rm -f "$tmp/oracle"; rmdir "$tmp"' EXIT
g++ -std=c++17 -O2 -I"$c/behavior_core" -I"$c/vision_core" -I"$c/system_state" "$d/oracle.cpp" "$c/behavior_core/behavior.cpp" -o "$tmp/oracle"
python3 -B "$d/analyze_w1.py" "$@" --oracle "$tmp/oracle"
