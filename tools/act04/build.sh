#!/bin/bash
set -eu
t="$PWD/tools/act04"
cd firmware/petfeeder/build
mkdir -p act04
b="$PWD/deploy-act04"
if [ ! -f act04/CMakeLists.txt ]; then
    cp -r act03/{components,main,managed_components,CMakeLists.txt,dependencies.lock,partitions.csv,sdkconfig.*} act04/
fi
python -B "$t/reviewer.py" init
cd act04
s=components/servo
cp "$t"/{fence.hpp,usb_r2.cpp,capture.cpp,interlock.hpp} "$s/"
echo '#define PROFILE 3' > "$s/variant.hpp"
sed 's/text\[64\]/text[256]/' ../act03/components/servo/usb_protocol.hpp > "$s/usb_protocol.hpp"
sed 's/PRIV_REQUIRES board/PRIV_REQUIRES mbedtls esp_app_format board/' ../act03/components/servo/CMakeLists.txt > "$s/CMakeLists.txt"
echo 'target_link_options(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=esp_panic_handler")' >> "$s/CMakeLists.txt"
cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2;sdkconfig.r3;sdkconfig.pad'
if [ ! -f "$b/build.ninja" ]; then
    idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_POWER_ONLY=ON -D CCACHE_ENABLE=0 reconfigure
fi
cmake --build "$b" --parallel 20
cmp "$b/partition_table/partition-table.bin" ../deploy-act03/partition_table/partition-table.bin
cmp dependencies.lock ../act03/dependencies.lock
xtensa-esp-elf-size "$b/petfeeder.elf"
