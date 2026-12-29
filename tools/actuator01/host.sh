#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
f=firmware/petfeeder
t=tools/actuator01
h=$f/build/host-act01
cmake -S "$f/tests" -B "$h"
cmake --build "$h" --parallel 8
ctest --test-dir "$h" --timeout 20 --output-on-failure
python -B "$t/stage.py" GPIO-DIAG
cat > "$h/r2_stubs/esp_cpu.h" <<'EOF'
#define DRAM_ATTR
#define CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ 240
unsigned esp_cpu_get_cycle_count(){ static unsigned t=0xffffffec; return t+=14; }
int xPortGetCoreID(){return 0;}
bool xPortInIsrContext(){return true;}
EOF
sed '/^#include "gpio_r3_test.inc"/,$d' "$f/tests/usb_r2_test.cpp" > "$h/diag.cpp"
echo '#endif' >> "$h/diag.cpp"
cat "$t/test_gpio.inc" >> "$h/diag.cpp"
cxx=(g++ -std=c++20 -Wall -Wextra -Werror -UNDEBUG -I"$h/r2_stubs" -I"$f/build/act01-GPIO-DIAG/components/servo")
"${cxx[@]}" -DCONFIG_PF_R3_DIAG=1 "$h/diag.cpp" -o "$h/diag"
for s in STOP disconnect IMMEDIATE_LOW TRANSIENT_READBACK_HIGH PERSISTENT_HIGH REBOUND_HIGH OUTPUT_LATCH_HIGH CONFIG_FAULT SHUTDOWN_UNCONFIRMED; do
    timeout 5 "$h/diag" "$s"
done
"${cxx[@]}" "$t/test_pwm.cpp" -o "$h/pwm"
timeout 5 "$h/pwm"
