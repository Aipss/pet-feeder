#!/usr/bin/env bash
# Usage: bash tools/integration/regress.sh NEW_OUTPUT VIS04_REPOSITORY
set -euo pipefail
out=$(realpath -m "${1:?new output directory required}")
b=$(realpath "${2:?VIS04 local repository required}")
cd "$(dirname "$0")/../.."
mkdir "$out"
mkdir "$out"/{a,b,d}
git archive 2911b039535fe72d674530b185b3e892daedf753 tools/act06/interface | tar -x -C "$out/a"
git archive 2282a88e9f49d1ede2c3af70fbfa8e50227b8b4d tools/feeding tools/demo01 | tar -x -C "$out/d"
git -C "$b" archive 54ec0e2467f02dc313047174778a90ebcd742033 tools/vis03 | tar -x -C "$out/b"
a=$out/a/tools/act06/interface
c=firmware/petfeeder/components
timeout 60 bash "$a/run.sh" "$PWD"
cc=("${CXX:-g++}" -std=c++17 -O2 -Wall -Wextra -Werror -pedantic -I"$a"
    -I"$c/behavior_core" -I"$c/system_state" -I"$c/vision_core")
check_mode() {
    local name=$1 v=$2
    shift 2
    echo "$name"
    timeout 40 "${cc[@]}" -I"$v/mocks" -I"$v" "$@" tools/integration/status_test.cpp \
        "$v/device.cpp" "$c/behavior_core/behavior.cpp" -o "$out/$name"
    timeout 10 "$out/$name"
}
v=tools/vis03
check_mode vis03 "$v"
check_mode vis04-manual "$out/b/$v"
check_mode vis04-standalone "$out/b/$v" -DVIS04_STANDALONE=1
timeout 40 "${cc[@]}" -I"$v/mocks" -I"$v" "$v/device_test.cpp" "$v/device.cpp" \
    "$c/behavior_core/behavior.cpp" -o "$out/mock"
timeout 10 "$out/mock" > "$out/b3.txt"
PYTHONPATH="$PWD/$v" timeout 15 python3 -B tools/integration/mixed_stream.py "$out/d" "$out/b3.txt"
(cd "$out/d/tools/feeding/tests" && timeout 20 python3 -B -m unittest field_test sense_test)
