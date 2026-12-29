#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
h=firmware/petfeeder/build/host-act02-client2
f=firmware/petfeeder
t=tools/actuator02/client2
python -B "$t/prepare.py" "$h"
s=$f/build/act02a-diag/components/servo
m=$f/build/host-act01/r2_stubs
sed '/^#include "gpio_r3_test.inc"/,$d' "$f/tests/usb_r2_test.cpp" > "$h/peer.cpp"
echo '#endif' >> "$h/peer.cpp"
# Start with genuine failed telemetry writes, through the original firmware TX path.
sed '/^    initialize();/a\    if (mode!="clean") { blocked=true; for(int j=0;j<3;j++){Log l{}; strcpy(l.line,"background"); assert(logs.put(l)); drain();} blocked=false; assert(log_drop==3); }' tools/actuator02/peer.inc >>"$h/peer.cpp"
g++ -std=c++20 -Wall -Wextra -Werror -UNDEBUG -DCONFIG_PF_R3_DIAG=1 -I"$m" -I"$s" "$h/peer.cpp" -o "$h/field-peer"
timeout 45 python -B "$t/test_pty.py" "$h"
