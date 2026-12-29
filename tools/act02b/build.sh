#!/bin/bash
set -eu
t=$PWD/tools/act02b
l=$PWD/logs/act02b
f=$PWD/firmware/petfeeder
d=$f/build/act02b
b=$f/build/deploy-act02b
if [ "${1:-}" = init ]; then
 mkdir -p "$d"
 cp -r "$f/build/act02a-diag"/{components,main,managed_components,CMakeLists.txt,dependencies.lock,partitions.csv,sdkconfig.*} "$d/"
 s=$d/components/servo
 cp tools/actuator01/fw/pwm.hpp "$s/"
 cp tools/actuator02/capture/main/capture.{cpp,hpp} "$s/"
 sed -i '/Link-only harness/,$d' "$s/capture.cpp"
 sed -i 's/list(APPEND sources "usb_r2.cpp")/list(APPEND sources "usb_r2.cpp" "capture.cpp")/;s/board esp_driver_gpio/board esp_driver_mcpwm esp_driver_gpio/' "$s/CMakeLists.txt"
 cat "$f/sdkconfig.bench" tools/actuator02/capture/sdkconfig.defaults >"$d/sdkconfig.pad"
 cd "$d"
 cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2;sdkconfig.r3;sdkconfig.pad'
 idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_POWER_ONLY=ON -D CCACHE_ENABLE=0 reconfigure
 cmake --build "$b" --parallel 22
 exit
fi
for p in "$@"; do
 s="$d/components/servo"
 cp "$t"/{engine.hpp,usb_r2.cpp} "$s/"
 echo "#define PROFILE $p" >"$s/variant.hpp"
 cmake --build "$b" --parallel 16 >"$l/build-$p.log" 2>&1 || { tail -50 "$l/build-$p.log"; exit 1; }
 o=$b/$p
 mkdir -p "$o"
 cp "$b"/petfeeder.{elf,bin,map} "$o/"
 cmp "$b/partition_table/partition-table.bin" "$f/build/deploy-ACT02-GPIO-DIAG/partition_table/partition-table.bin"
 xtensa-esp-elf-size "$o/petfeeder.elf"
 sha256sum "$o"/petfeeder.{bin,elf}
done
