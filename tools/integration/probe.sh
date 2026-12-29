#!/usr/bin/env bash
# Compile-only sizing experiment. Run after tools/vis03/candidate.sh in a fresh tree.
set -euo pipefail
cd "$(dirname "$0")/../../firmware/petfeeder"
out=$PWD/build/int01a
mkdir "$out"
mkdir "$out/offline"
cp ../../tools/vis03/offline.py "$out/offline/sitecustomize.py"
export PYTHONPATH="$out/offline" IDF_COMPONENT_CHECK_NEW_VERSION=0 CCACHE_DISABLE=1
openssl x509 -in "$1" -noout -subject
openssl x509 -in "$1" -out "$out/ca.pem"
cp -r build/demo01-src "$out/src"
cp sdkconfig.network sdkconfig.onenet "$out/src/"
cd "$out/src"
python -B - <<'PY'
from pathlib import Path
if list(Path('components').rglob('*.private.*')):
    raise SystemExit("Use a credential-free stage")
def replace(file, old, new):
    p = Path(file)
    s = p.read_text()
    if s.count(old) != 1:
        raise SystemExit(file)
    p.write_text(s.replace(old, new))
# Require the exact read-only telemetry combination in both generated guards.
required = ' || !CONFIG_PETFEEDER_NETWORK || !CONFIG_PETFEEDER_TIME_SERVICE || !CONFIG_PETFEEDER_ONENET || CONFIG_PETFEEDER_ONENET_REMOTE'
replace('components/board/board.hpp',
        ' || CONFIG_PETFEEDER_NETWORK || CONFIG_PETFEEDER_TIME_SERVICE || CONFIG_PETFEEDER_ONENET\n#error "H04-A requires offline Deploy dashboard"',
        required+'\n#error "Expected INT01A telemetry probe"')
replace('main/sense.cpp', ' || CONFIG_PETFEEDER_ONENET || CONFIG_PETFEEDER_NETWORK\n#error Sense requires locked offline F',
        required+'\n#error Expected locked INT01A telemetry probe')
replace('components/onenet/CMakeLists.txt','../../../../certificate.pem','../../../ca.pem')
PY
idf.py -B "$out/idf" -D SDKCONFIG="$out/idf/sdkconfig" -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal;sdkconfig.network;sdkconfig.onenet' -D CCACHE_ENABLE=0 reconfigure
for flag in BOARD_DEPLOY HX_RAW HX_CAL UART_ENVIRONMENT SSD1309 NETWORK TIME_SERVICE ONENET; do
    grep -qx "CONFIG_PETFEEDER_${flag}=y" "$out/idf/sdkconfig"
done
if grep -Eq '^CONFIG_(PF_R2_USB|PETFEEDER_(SERVO|DISPENSE|FEEDING|ONENET_REMOTE|BOARD_ACTUATION_ALLOWED|USB_DEBUG))=y' "$out/idf/sdkconfig"; then exit 1; fi
cmake --build "$out/idf" -j 12
idf.py -B "$out/idf" size
