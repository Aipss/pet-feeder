#!/usr/bin/env bash
set -eu
d=$(cd "$(dirname "$0")" && pwd)
c="$d/../../../firmware/petfeeder/components"
g++ -std=c++17 -Wall -Wextra -Werror -pedantic -I"$1" -I"$c" -I"$c/system_state" -I"$c/vision_core" "$d/run.cpp" "$c"/{feeding,dispense}/controller.cpp -lcrypto -o "$2"
g++ -std=c++17 -Wall -Wextra -Werror -pedantic -I"$1" -I"$c" -I"$c/system_state" -I"$c/vision_core" "$d/protocol.cpp" -o "$2.protocol"
