#!/bin/bash
set -eu
base='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.network_monitor'
probe="$base;sdkconfig.ssd1309;sdkconfig.probe"
case "$1" in
 H05-B1-PWR-R3|H05-B1-PWR-R3-DRY|H05-B1-PWR-R2|H05-B1-PWR-R2-DRY)
    cfg="sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2"
    if [[ "$1" == H05-B1-PWR-R3* ]]; then cfg="$cfg;sdkconfig.r3"; fi
    if [[ "$1" == *-DRY ]]; then cfg="$cfg;sdkconfig.r2dry"; fi ;;
 A) cfg=$base ;;
 B) cfg=$probe ;;
 C) cfg="$probe;sdkconfig.network;sdkconfig.onenet" ;;
 D) cfg="$base;sdkconfig.ssd1309;sdkconfig.environment_uart" ;;
 E) cfg="$base;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw" ;;
 F|H05-A|H05-B|H05-B1-PWR) cfg="$base;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal" ;;
 *) exit 2 ;;
esac
b=build/deploy-$1
h05=OFF
bench=OFF
power=OFF
if [[ "$1" == H05-B1-PWR-R[23]* ]]; then power=ON; fi
if [[ "$1" == H05-B1-PWR ]]; then power=ON; cfg="$cfg;sdkconfig.power"; fi
if [[ "$1" == H05-B ]]; then bench=ON; cfg="$cfg;sdkconfig.bench"; fi
if [[ "$1" == H05-A ]]; then h05=ON; fi
if [[ "$1" == D ]]; then b=build/h03c-dashboard-D; fi
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_H05_A="$h05" -D PF_H05_B="$bench" -D PF_POWER_ONLY="$power" -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 16
idf.py -B "$b" size
