#!/bin/bash
set -eu
f=firmware/petfeeder
h=$f/build/host-act02c
includes=(-I$f/components/feeding -I$f/components/system_state -I$f/components/vision_core)
g++ -std=c++20 -Wall -Wextra -Werror "${includes[@]}" tools/act02c/port_test.cpp "$f/components/feeding/controller.cpp" -o "$h/port"
"$h/port"
xtensa-esp-elf-g++ -mlongcalls -std=gnu++20 -Wall -Wextra -Werror "${includes[@]}" -c tools/act02c/port_test.cpp -o "$h/port.o"
