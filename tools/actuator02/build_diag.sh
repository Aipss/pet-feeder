#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python -B tools/actuator02/stage.py
cd firmware/petfeeder/build/act02a-diag
b="$PWD/../deploy-ACT02-GPIO-DIAG"
cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2;sdkconfig.r3'
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_POWER_ONLY=ON -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 16
idf.py -B "$b" size
cmp dependencies.lock ../../dependencies.lock
