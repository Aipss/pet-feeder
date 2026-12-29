#!/usr/bin/env bash
# Usage: bash tools/integration/regress.sh NEW_OUTPUT
set -euo pipefail
out=$(realpath -m "${1:?new output directory required}")

cd "$(dirname "$0")/../.."
mkdir "$out"
mkdir "$out/v3"
git archive 081bd3bc4268980562fe20fa5d2c93c455711a2d tools/vis03 | tar -x -C "$out/v3"
a=tools/act06/interface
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
check_mode vis03 "$out/v3/$v"
check_mode vis04-manual "$v"
check_mode vis04-standalone "$v" -DVIS04_STANDALONE=1
timeout 40 "${cc[@]}" -I"$v/mocks" -I"$v" "$v/device_test.cpp" "$v/device.cpp" \
    "$c/behavior_core/behavior.cpp" -o "$out/mock"
timeout 10 "$out/mock" > "$out/b3.txt"
PYTHONPATH="$PWD/$v" timeout 15 python3 -B tools/integration/mixed_stream.py "$PWD" "$out/b3.txt"
(cd tools/feeding/tests && timeout 20 python3 -B -m unittest field_test sense_test)

for mode in manual standalone; do
    flags=()
    if [[ $mode == standalone ]]; then flags=(-DVIS04_STANDALONE=1); fi
    timeout 40 "${cc[@]}" -I"$v/mocks" -I"$v" "${flags[@]}" "$v/modes.cpp" "$v/device.cpp" \
        "$c/behavior_core/behavior.cpp" -o "$out/$mode"
    timeout 10 "$out/$mode"
done
