#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/capture"
b="$PWD/../../../firmware/petfeeder/build/act02-capture"
idf.py -B "$b" -D SDKCONFIG="$b/sdkconfig" -D CCACHE_ENABLE=0 reconfigure
cmake --build "$b" --parallel 12
xtensa-esp-elf-nm -SC "$b/act02_capture_link_test.elf" | grep -E 'act02_capture_|mcpwm_capture_default_isr|::edge\(|::data$| T app_main'
