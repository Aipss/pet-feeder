#!/bin/bash
set -eu
f=firmware/petfeeder
h=$f/build/host-act04
s=$f/build/act04/components/servo
mkdir -p "$h"/{soc,hal,driver}
cp -r "$f/build/host-act01/r2_stubs/." "$h/"
touch "$h/hal/gpio_ll.h" "$h/driver/ledc.h" "$h/esp_rom_gpio.h" "$h/soc/ledc_reg.h"
sed '/^#include "usb_r2.cpp"/,$d; /int gpio_config(gpio_config_t \*p) {/a\    if(p->pin_bit_mask==4)regs[4]=1;
s/regs\[15\]/regs[17]/
 /static void REG_WRITE(int i,unsigned v) {/a\    if(i==17){assert(v==4);regs[5]\&=~4u;return;}
 /regs\[2\]=(i||force_input)/a\    if(!i \&\& first_only) force_input=false;
 /static bool force_input/i\static bool first_only;
' "$f/tests/usb_r2_test.cpp" >"$h/test.cpp"
sed '/^#include "usb_r2.cpp"/,$d; s/int esp_reset_reason(){return 1;}/int cause=1; int esp_reset_reason(){return cause;}/; s/+120000/+pulse*80/; /extern "C" bool act02_capture_begin/i\unsigned pulse=1500;
' tools/act02b/mock.inc >>"$h/test.cpp"
cat tools/act04/inject.inc >>"$h/test.cpp"
g++ -std=c++20 -UNDEBUG -DCONFIG_PF_R3_DIAG=1 -I"$h" -I"$s" "$h/test.cpp" -o "$h/peer"
for name in locked panic wrong_boot wrong_arg bad_sig first_jog normal transient persistent rebound latch incomplete extra missing phase mask unloaded unsafe stuck_fast stop early_stop disconnect bad usb timer_fail backup duplicate expire timeout no_beat no_stop wrong_review late_high jog_lo jog_hi;do
    timeout 4 "$h/peer" "$name" >"logs/act04/SIM-$name.log"
    echo PASS "$name"
done
