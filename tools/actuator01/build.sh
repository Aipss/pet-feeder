#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for p in GPIO-DIAG PWM-HOLD; do
    if [[ -n ${1:-} && $1 != "$p" ]]; then continue; fi
    python -B stage.py "$p"
    (
    cd "../../firmware/petfeeder/build/act01-$p"
    b="$PWD/../deploy-ACT01-$p"
    cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.power;sdkconfig.r2;sdkconfig.r3'
    if [[ $p == PWM-HOLD ]]; then cfg="$cfg;sdkconfig.bench"; fi
    idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D PF_POWER_ONLY=ON -D CCACHE_ENABLE=0 reconfigure
    cmake --build "$b" --parallel 16
    idf.py -B "$b" size
    cmp dependencies.lock ../../dependencies.lock
    )
done
