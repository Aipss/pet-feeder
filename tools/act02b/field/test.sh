#!/bin/bash
set -eu
t=tools/act02b
f=firmware/petfeeder
h=$f/build/host-act02b-r1
s=$f/build/act02b-r1/components/servo
mkdir -p "$h"/{soc,hal,driver}
cp -r "$f/build/host-act01/r2_stubs/." "$h/"
cp "$s"/{variant.hpp,capture.hpp,engine.hpp,usb_r2.cpp} "$h/"
touch "$h/hal/gpio_ll.h" "$h/driver/ledc.h" "$h/esp_rom_gpio.h" "$h/soc/ledc_reg.h"
sed '/^#include "usb_r2.cpp"/,$d; /int gpio_config(gpio_config_t \*p) {/a\    if(p->pin_bit_mask==4)regs[4]=1;
s/regs\[15\]/regs[17]/
 /static void REG_WRITE(int i,unsigned v) {/a\    if(i==17){assert(v==4);regs[5]\&=~4u;return;}
' "$f/tests/usb_r2_test.cpp" >"$h/test.cpp"
cat >>"$h/test.cpp" <<'CPP'
constexpr int GPIO_ENABLE_W1TC_REG=17,LEDC_LSTIMER1_VALUE_REG=15,LEDC_LSTIMER1_CNT_M=16383,LEDC_LSCH1_DUTY_R_REG=16;
#define REG_SET_BIT(i,v) (regs[i]|=(v))
#define REG_CLR_BIT(i,v) (regs[i]&=~(v))
CPP
sed '/cmd("B GO 77 42");/a\    assert(playing && regs[4]==75 && !(regs[5]\&4));regs[16]=1229<<4;\n    if(test=="unloaded")regs[16]=0;\n    if(test=="phase")regs[15]=10240;\n    if(test=="mask")regs[4]=74;\n    if(test=="early_stop")cmd("STOP");
 s/assert(st.live() \&\& highs/assert((st.live() || test=="early_stop") \&\& highs/
 /if(j==8){/a\            if(test=="normal")assert(st.phase==running && regs[4]==74);
 /assert(complete /a\    assert(regs[4]==1);if(test=="phase"||test=="unloaded"||test=="mask"||test=="early_stop")assert(!st.first);
' "$t/mock.inc" >>"$h/test.cpp"
compile_peer(){ g++ -std=c++20 -UNDEBUG -DCONFIG_PF_R3_DIAG=1 -I"$h" -I"$s" "$h/test.cpp" -o "$h/peer"; }
compile_peer
timeout 4 "$h/peer" locked >/dev/null
echo PASS locked
# Host stub only, no device target.
sed -i 's/static_assert(PROFILE==1);return false;/static_assert(PROFILE==1);return true;/' "$h/usb_r2.cpp"
compile_peer
for name in normal expire stop disconnect bad unsafe usb transient persistent timeout unloaded phase mask early_stop;do
 timeout 4 "$h/peer" "$name" >"$h/$name.log"
 echo PASS "$name"
done
