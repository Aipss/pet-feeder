#!/bin/bash
set -eu
t=tools/act02b
l=logs/act02b
f=firmware/petfeeder
h=$f/build/host-act02b
mkdir -p "$h/hal" "$h/driver"
cp -r "$f/build/host-act01/r2_stubs/." "$h/"
cp "$f"/build/act02b/components/servo/{capture.hpp,engine.hpp,usb_r2.cpp} "$h/"
touch "$h/hal/gpio_ll.h" "$h/driver/ledc.h" "$h/esp_rom_gpio.h"
sed '/^#include "usb_r2.cpp"/,$d; /int gpio_config(gpio_config_t \*p) {/a\    if(p->pin_bit_mask==4)regs[4]=1;' "$f/tests/usb_r2_test.cpp" >"$h/test.cpp"
cat "$t/mock.inc" >>"$h/test.cpp"
g++ -std=c++20 "$t/test.cpp" -o "$h/unit"
"$h/unit"
g++ -std=c++20 -I"$h" tools/actuator02/test_capture.cpp -o "$h/cap"
"$h/cap"
for i in 1 2 3; do
 echo "#define PROFILE $i" > "$h/variant.hpp"
 compile(){ g++ -std=c++20 -UNDEBUG -DCONFIG_PF_R3_DIAG=1 -I"$h" -I"$f/build/act02b/components/servo" "$h/test.cpp" -o "$h/peer"; }
 if (( i!=1 ));then
 cp "$t/usb_r2.cpp" "$h/"
 compile
 "$h/peer" locked > "$l/SIM-$i-locked.log"
 fi
 sed 's/return PROFILE==1;/return true;/' "$t/usb_r2.cpp" >"$h/usb_r2.cpp"
 compile
 for s in normal expire stop disconnect bad unsafe usb transient persistent timeout;do
   timeout 4 "$h/peer" "$s" >"$l/SIM-$i-$s.log"
   echo "PASS $i $s"
 done
done
