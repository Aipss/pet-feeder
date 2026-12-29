#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../firmware/petfeeder"
case "$1" in CORE|FULL) ;; *) exit 2;; esac
case "$2" in
offline) test ! -e components/network/wifi_credentials.private.hpp && test ! -e components/onenet/onenet_credentials.private.hpp || exit 3;;
private) python3 -B "$here/prepare_w2_private.py" --check;;
*) exit 2;;
esac
b="$PWD/build/w2-$2-$1"
set +u
source "${IDF_PATH:-$HOME/esp/esp-idf}/export.sh"
idf.py --version | grep 'v5\.5\.4'
export IDF_COMPONENT_CHECK_NEW_VERSION=0 IDF_COMPONENT_MANAGER_NETWORK_MODE=offline
cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.network_monitor;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.network;sdkconfig.onenet;sdkconfig.sense_iot'
if [[ $1 == FULL ]]; then cfg="$cfg;sdkconfig.sense_iot_full"; fi
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 16
idf.py -B "$b" size
python "$here/manifest.py" "$b" "$1" "$2"
