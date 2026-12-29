#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
h=firmware/petfeeder/build/host-act02
t=tools/actuator02
f=firmware/petfeeder
mkdir -p "$h"
cxx=(g++ -std=c++20 -Wall -Wextra -Werror -UNDEBUG)
"${cxx[@]}" -I"$t/capture/main" "$t/test_capture.cpp" -o "$h/math"
timeout 10 "$h/math"
# Use the exact field dispatcher with only IDF/peripheral doubles.
s=$f/build/act02a-diag/components/servo
m=$f/build/host-act01/r2_stubs
test -f "$m/esp_cpu.h"
sed '/^#include "gpio_r3_test.inc"/,$d' "$f/tests/usb_r2_test.cpp" > "$h/peer.cpp"
echo '#endif' >> "$h/peer.cpp"
cat "$t/peer.inc" >> "$h/peer.cpp"
"${cxx[@]}" -DCONFIG_PF_R3_DIAG=1 -I"$m" -I"$s" "$h/peer.cpp" -o "$h/field-peer"
timeout 30 python -B "$t/test_pty.py"
sed '/^#include "gpio_r3_test.inc"/,$d' "$f/tests/usb_r2_test.cpp" > "$h/guard.cpp"
echo '#endif' >> "$h/guard.cpp"
sed -e 's/ACT01-GPIO-DIAG/ACT02-GPIO-DIAG/' -e 's/diagnostic("diag arm ISOLATED"/diagnostic("diag arm B_REMOVED SERVO_REMOVED"/' tools/actuator01/test_gpio.inc >> "$h/guard.cpp"
"${cxx[@]}" -DCONFIG_PF_R3_DIAG=1 -I"$m" -I"$s" "$h/guard.cpp" -o "$h/guard"
for case in STOP disconnect IMMEDIATE_LOW TRANSIENT_READBACK_HIGH PERSISTENT_HIGH REBOUND_HIGH OUTPUT_LATCH_HIGH CONFIG_FAULT SHUTDOWN_UNCONFIRMED; do
    timeout 5 "$h/guard" "$case"
done
