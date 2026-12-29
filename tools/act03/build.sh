#!/bin/bash
set -eu
t=$PWD/tools/act03
l=$PWD/logs/act03
cd firmware/petfeeder/build
mkdir -p act03
cp -r act02b/{components,main,managed_components,CMakeLists.txt,dependencies.lock,partitions.csv,sdkconfig.*} act03/
cd act03
s=components/servo
cp "$t"/{fence.hpp,usb_r2.cpp,capture.cpp} "$s/"
b=$PWD/../deploy-act03
cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2;sdkconfig.r3;sdkconfig.pad'
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_POWER_ONLY=ON -D CCACHE_ENABLE=0 reconfigure
for p in 2 3;do
 echo "#define PROFILE $p" >"$s/variant.hpp"
 cmake --build "$b" --parallel 24
 mkdir -p "$b/$p"
 cp "$b"/petfeeder.{bin,elf,map} "$b/$p/"
 cmp "$b/partition_table/partition-table.bin" ../deploy-act02b/partition_table/partition-table.bin
 xtensa-esp-elf-size "$b/$p/petfeeder.elf"
done
