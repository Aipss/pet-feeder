#!/usr/bin/env bash
set -eu
d=$(cd "$(dirname "$0")" && pwd)
c="$d/../../../firmware/petfeeder/components"
g++ -std=c++17 -O1 -Wall -Wextra -Werror -pedantic -I"$1" -I"$2" -I"$c" -I"$c/system_state" -I"$c/vision_core" "$d/final.cpp" "$2/behavior.cpp" "$c"/{dispense,feeding}/controller.cpp -lcrypto -o "$3"
g++ -std=c++17 -O1 -Wall -Wextra -Werror -pedantic -I"$1" -I"$c" -I"$c/system_state" -I"$c/vision_core" "$d/ledger.cpp" "$c"/{dispense,feeding}/controller.cpp -lcrypto -o "$3.ledger"
