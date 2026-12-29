#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../firmware/petfeeder"
case "${1:-}" in CORE|FULL) ;; *) exit 2;; esac
mode=${2:-offline}
case "$mode" in
offline) test -z "$(find components -name '*.private.*' -print -quit)" ;;
private) python3 -B ../../tools/integration/field_check.py ;;
*) exit 2;;
esac
suffix=${3:-}
[[ "$suffix" =~ ^(-[a-z0-9]+)?$ ]] || exit 2
b="$PWD/build/int01b/$mode-$1$suffix"
mkdir -p "$PWD/build/int01b"
mkdir "$b"
if [[ $mode == private ]]; then exec >"$b/private.log" 2>&1; fi
set +u
source "${IDF_PATH:-$HOME/esp/esp-idf}/export.sh"
idf.py --version | grep -F 'v5.5.4'
export IDF_COMPONENT_CHECK_NEW_VERSION=0 IDF_COMPONENT_MANAGER_NETWORK_MODE=offline
cfg='sdkconfig.defaults;sdkconfig.deploy;sdkconfig.network_monitor;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.network;sdkconfig.onenet;sdkconfig.sense_iot;sdkconfig.int01b'
if [[ $1 == FULL ]]; then cfg="$cfg;sdkconfig.sense_iot_full"; fi
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D SDKCONFIG_DEFAULTS="$cfg" -D CCACHE_ENABLE=0 reconfigure
grep -qx CONFIG_INT01B=y "$b/sdkconfig"
cmake --build "$b" --parallel 12
idf.py -B "$b" size
idf.py -B "$b" size-components > "$b/components.txt"
python ../../tools/w2/manifest.py "$b" "$1" "$mode"
