#!/usr/bin/env bash
# Run after regress.sh with the same output directory, under ESP-IDF v5.5.4.
# Compile an isolated translation unit only. No IDF configuration or linking.
set -euo pipefail
out=$(realpath "${1:?regression output required}")
cd "$(dirname "$0")/../.."
c=firmware/petfeeder/components
cat > "$out/layout.cpp" <<'CPP'
#include "vision_report.hpp"
using namespace petfeeder::integration;
VisionReport sample(const petfeeder::system_state::VisionSnapshot &raw) {
    return read_vision_report(raw);
}
// Size markers in this object only.
char report_bytes[sizeof(VisionReport)];
char view_bytes[sizeof(StatusView)];
char actuator_bytes[sizeof(ActuatorReport)];
CPP
cc=(xtensa-esp32s3-elf-g++ -std=gnu++17 -Os -fno-exceptions -fno-rtti -DESP_PLATFORM
    -Itools/integration -I"$c/vision_core" -I"$c/behavior_core" -I"$c/system_state"
    -fstack-usage -Wall -Wextra -Werror -c "$out/layout.cpp")
for mode in vis03 standalone; do
    flags=(-I"$out/v3/tools/vis03")
    if [[ $mode == standalone ]]; then
        flags=(-Itools/vis03 -DVIS04_STANDALONE=1)
    fi
    echo "$mode"
    "${cc[@]}" "${flags[@]}" -o "$out/$mode.o"
    xtensa-esp32s3-elf-nm -S -C -t d "$out/$mode.o" | grep -E '(_bytes$| U | T )'
    cat "$out/$mode.su"
done
if "${cc[@]}" -I"$out/v3/tools/vis03" -DVIS04_STANDALONE=1 -o "$out/wrong.o" 2>"$out/negative.txt"; then
    echo 'Unexpected VIS03 standalone build' >&2
    exit 1
fi
grep -q BehaviorView "$out/negative.txt"
echo 'PASS incompatible VIS03 standalone configuration rejected'
