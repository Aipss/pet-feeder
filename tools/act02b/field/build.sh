#!/bin/bash
set -eu
python3 -B tools/act02b/field/stage.py
cd firmware/petfeeder/build/act02b-r1
b=$PWD/../deploy-act02b-r1
cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2;sdkconfig.r3;sdkconfig.pad'
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_POWER_ONLY=ON -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 24
cmp "$b/partition_table/partition-table.bin" ../deploy-act02b/partition_table/partition-table.bin
xtensa-esp-elf-size "$b/petfeeder.elf"
