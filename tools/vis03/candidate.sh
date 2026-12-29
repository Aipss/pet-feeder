#!/usr/bin/env bash
# From a clean independent clone with local, locked managed_components.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
fw=$(realpath "$here/../../firmware/petfeeder")
out="$fw/build/vis03-target"
test ! -e "$fw/build/demo01-src" || { echo 'Use a fresh clone without an existing SENSE stage'; exit 2; }
test -d "$fw/managed_components"
mkdir -p "$out/tmp/offline"
export TMPDIR="$out/tmp" XDG_CACHE_HOME="$out/tmp" PYTHONDONTWRITEBYTECODE=1
cp "$here/offline.py" "$TMPDIR/offline/sitecustomize.py"
export PYTHONPATH="$TMPDIR/offline" IDF_COMPONENT_CHECK_NEW_VERSION=0 CCACHE_DISABLE=1
python -B "$here/../demo01/sense/stage.py"
cd "$fw/build/demo01-src"
python -B "$here/integrate.py" "$PWD"
idf.py -B "$out" -D SDKCONFIG="$out/sdkconfig" -D 'SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.deploy;sdkconfig.ssd1309;sdkconfig.environment_uart;sdkconfig.raw;sdkconfig.cal' -D CCACHE_ENABLE=0 reconfigure
cmake --build "$out" -j 4
idf.py -B "$out" size
