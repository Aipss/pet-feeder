#!/usr/bin/env bash
# Run from anywhere. Only a fresh output folder receives compiled/test artifacts.
set -eu
base=$(cd "$(dirname "$0")" && pwd)
c="$base/../../firmware/petfeeder/components"
if [[ $# != 1 && $# != 3 ]]; then
 echo "Usage: bash regress.sh NEW_OUTPUT [H04_LOG R3_LOG]" >&2
 exit 2
fi
if [[ $# == 3 ]]; then
 for p in "$2" "$3"; do [[ -f $p ]] || { echo "Missing local history: $p" >&2; exit 2; }; done
 h=$(realpath "$2"); b=$(realpath "$3")
fi
mkdir "$1"
cd "$1"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p build data/{simulation,real} fixtures examples demo
cp "$base/fixtures/vision_events.jsonl" fixtures/
cp "$c/feeding/flap_port.hpp" build/
patch --batch --fuzz=0 build/flap_port.hpp < "$base/tests/flap.patch"
g++ -std=c++17 -Wall -Wextra -Werror -Ibuild -I"$c/feeding" -I"$c/system_state" -I"$c/vision_core" "$base/tests/session.cpp" "$c/feeding/controller.cpp" -o build/session
for t in sim limits adapters; do timeout 30 python3 "$base/tests/$t.py"; done
if [[ $# == 3 ]]; then
 python3 "$base/analysis/history.py" "$h" "$b"
 python3 "$base/demo/package.py"
else
 echo "SIMULATION only. Historical demo skipped. Supply both local logs to enable."
fi
