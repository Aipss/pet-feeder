#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
python -B stage.py
cd ../../../firmware/petfeeder/build/demo01-src
b="$PWD/../deploy-DEMO-01-SENSE"
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal' -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 16
idf.py -B "$b" size
