#!/bin/bash
set -eu
t=tools/act02b
f=firmware/petfeeder
h=$f/build/host-act03
s=$f/build/act03/components/servo
mkdir -p "$h"/{soc,hal,driver}
cp -r "$f/build/host-act01/r2_stubs/." "$h/"
cp "$s"/{variant.hpp,capture.hpp,engine.hpp,usb_r2.cpp} "$h/"
touch "$h/hal/gpio_ll.h" "$h/driver/ledc.h" "$h/esp_rom_gpio.h" "$h/soc/ledc_reg.h"
sed '/^#include "usb_r2.cpp"/,$d; /int gpio_config(gpio_config_t \*p) {/a\    if(p->pin_bit_mask==4)regs[4]=1;
s/regs\[15\]/regs[17]/
 /static void REG_WRITE(int i,unsigned v) {/a\    if(i==17){assert(v==4);regs[5]\&=~4u;return;}
' "$f/tests/usb_r2_test.cpp" >"$h/test.cpp"
cat >>"$h/test.cpp" <<'CPP'
#include "variant.hpp"
using esp_timer_handle_t=int;
struct esp_timer_create_args_t{void(*callback)(void*);const char *name;};
int esp_timer_create(esp_timer_create_args_t*,int*){return 0;}
bool timer_fail=false;
int esp_timer_start_once(int,unsigned n){assert(n==(PROFILE==2?1000000:185000));return timer_fail;}
constexpr int GPIO_ENABLE_W1TC_REG=17,LEDC_LSTIMER1_VALUE_REG=15,LEDC_LSTIMER1_CNT_M=16383,LEDC_LSCH1_DUTY_R_REG=16;
#define REG_SET_BIT(i,v) (regs[i]|=(v))
#define REG_CLR_BIT(i,v) (regs[i]&=~(v))
CPP
sed '/cmd("B GO 77 42");/a\    if(wave)assert(playing && regs[4]==75 && !(regs[5]\&4));regs[16]=1229<<4;\n    if(test=="unloaded")regs[16]=0;\n    if(test=="phase")regs[15]=10240;\n    if(test=="mask")regs[4]=74;\n    if(test=="early_stop")cmd("STOP");
 s/assert(st.live() \&\& highs/assert((st.live() || test=="early_stop") \&\& highs/
 /now+=10000;/i\        if(wave && st.phase==running && j>=8 && j<=16 && j%2==0){\n            now+=4000; if(j!=16 || test!="missing")on_fall();\n            if(j==16 && test=="extra")on_fall();\n            if(test=="normal")assert(regs[4]==(j==16?75:74));now-=4000;\n        }
 /assert(complete /a\    assert(regs[4]==1);if(test=="phase"||test=="unloaded"||test=="mask"||test=="early_stop")assert(!st.first);
' "$t/mock.inc" |sed 's/B arm/D arm/g;s/B GO/D GO/g;s/B beat/D beat/g;s/j<=60/j<=110/;s/j%4==0/j%4==0 \&\& (PROFILE!=2 || j<94)/
s/PROFILE==2?" 1":" 1500"/PROFILE==2?" 1000 77":" 1500 77"/
/cmd(std::string/i\    if(test=="wrong_boot"||test=="wrong_arg"){cmd("D arm 42 "+std::to_string(PROFILE)+(test=="wrong_arg"?" 2000 77":PROFILE==2?" 1000 76":" 1500 76"));assert(!st.used \&\& !highs);return 0;}
/cmd("D GO 77 42");/i\    if(test=="timer_fail"){timer_fail=true;cmd("D GO 77 42");assert(st.fault \&\& !highs);return 0;}
/if(j==8){/a\            if(test=="duplicate")cmd("D GO 77 42");if(test=="fallback")backup_cut(nullptr);if(test=="pad_high")regs[2]|=4;
 /cmd(std::string/i\    if(test=="jog_lo"||test=="jog_hi"){cmd(test=="jog_lo"?"D arm 42 3 1480 77":"D arm 42 3 1520 77");assert(st.phase==armed);cmd("D GO 77 42");cmd("D beat 77 1");now+=60000;regs[16]=duty(st.us)<<4;poll_once(true);assert(st.phase==running \&\& playing);cmd("STOP");assert(!playing \&\& !(regs[6]\&2));return 0;}
 /tick();poll_once(true);/i\        if(test=="timer"\&\&now>=st.window.limit)backup_cut(nullptr);
s/pass==(test=="normal")/pass==(test=="normal"||test=="timer")/' >>"$h/test.cpp"
compile_peer(){ g++ -std=c++20 -UNDEBUG -DCONFIG_PF_R3_DIAG=1 -I"$h" -I"$s" "$h/test.cpp" -o "$h/peer"; }
for i in 2 3;do
 echo "#define PROFILE $i" >"$h/variant.hpp"
 cp tools/act03/usb_r2.cpp "$h/"
 more='jog_lo jog_hi unloaded phase mask missing extra'
 if ((i==3)); then
 compile_peer
 timeout 4 "$h/peer" locked >/dev/null
 echo PASS "$i" locked
 sed -i 's/return PROFILE==2;/return true;/' "$h/usb_r2.cpp"
 fi
 if ((i==2));then more='timer pad_high';fi
 compile_peer
 for name in normal wrong_boot wrong_arg timer_fail duplicate fallback expire stop disconnect bad unsafe usb transient persistent timeout early_stop $more;do
 timeout 4 "$h/peer" "$name" >"logs/act03/SIM-$i-$name.log"
 echo PASS "$i" "$name"
 done
done
