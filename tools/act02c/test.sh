#!/bin/bash
set -eu
t=tools/act02b
f=firmware/petfeeder
h=$f/build/host-act02c
s=$f/build/act02c/components/servo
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
sed '/cmd("B GO 77 42");/a\    if(wave)assert(playing && regs[4]==75 && !(regs[5]\&4));regs[16]=1229<<4;\n    if(test=="unloaded")regs[16]=0;\n    if(test=="phase")regs[15]=10240;\n    if(test=="mask")regs[4]=74;\n    if(test=="early_stop")cmd("STOP");
 s/assert(st.live() \&\& highs/assert((st.live() || test=="early_stop") \&\& highs/
 /now+=10000;/i\        if(wave && st.phase==running && j>=8 && j<=16 && j%2==0){\n            now+=4000; if(j!=16 || test!="missing")on_fall();\n            if(j==16 && test=="extra")on_fall();\n            if(test=="normal")assert(regs[4]==(j==16?75:74));now-=4000;\n        }
 /assert(complete /a\    assert(regs[4]==1);if(test=="phase"||test=="unloaded"||test=="mask"||test=="early_stop")assert(!st.first);
' "$t/mock.inc" |sed 's/B arm/C arm/g;s/B GO/C GO/g;s/B beat/C beat/g' >>"$h/test.cpp"
compile_peer(){ g++ -std=c++20 -UNDEBUG -DCONFIG_PF_R3_DIAG=1 -I"$h" -I"$s" "$h/test.cpp" -o "$h/peer"; }
for i in 1 2 3;do
 echo "#define PROFILE $i" >"$h/variant.hpp"
 cp tools/act02c/usb_r2.cpp "$h/"
 more='unloaded phase mask missing extra'
 if ((i!=1)); then
 compile_peer
 timeout 4 "$h/peer" locked >/dev/null
 echo PASS "$i" locked
 sed -i 's/return PROFILE==1;/return true;/' "$h/usb_r2.cpp"
 fi
 if ((i==2));then more='';fi
 compile_peer
 for name in normal expire stop disconnect bad unsafe usb transient persistent timeout early_stop $more;do
 timeout 4 "$h/peer" "$name" >"logs/act02c/SIM-$i-$name.log"
 echo PASS "$i" "$name"
 done
done
