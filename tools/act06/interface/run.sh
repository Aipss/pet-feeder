#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -f "$out/example" "$out/test_actuator" "$out/test_transactions" "$out/test_controllers"; rmdir "$out"' EXIT
cc=("${CXX:-g++}" -std=c++17 -Wall -Wextra -Werror -pedantic)
for src in example test_actuator test_transactions; do
    "${cc[@]}" "$src.cpp" -o "$out/$src"
    timeout 10 "$out/$src"
done
if [ "$#" -eq 1 ]; then
    c="$1/firmware/petfeeder/components"
    "${cc[@]}" -I"$c" -I"$c/system_state" -I"$c/vision_core" test_controllers.cpp \
        "$c/dispense/controller.cpp" "$c/feeding/controller.cpp" -o "$out/test_controllers"
    timeout 10 "$out/test_controllers"
fi
