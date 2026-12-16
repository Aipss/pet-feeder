#!/bin/bash
set -eu
base='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.network_monitor'
probe="$base;sdkconfig.ssd1309;sdkconfig.probe"
case "$1" in
 A) cfg=$base ;;
 B) cfg=$probe ;;
 C) cfg="$probe;sdkconfig.network;sdkconfig.onenet" ;;
 D) cfg="$base;sdkconfig.ssd1309;sdkconfig.environment_uart" ;;
 *) exit 2 ;;
esac
b=build/deploy-$1
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 16
idf.py -B "$b" size
