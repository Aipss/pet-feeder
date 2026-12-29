#!/usr/bin/env bash
set -eu
d=$(cd "$(dirname "$0")" && pwd)
c="$d/../../../firmware/petfeeder/components"
cc=xtensa-esp32s3-elf-g++
"$cc" --version
args=(-std=gnu++17 -Os -I"$1" -I"$c" -I"$c/system_state" -I"$c/vision_core" -c)
for part in feeding dispense; do
 "$cc" "${args[@]}" -fno-exceptions "$c/$part/controller.cpp" -o "$part.o"
done
if "$cc" "${args[@]}" -fno-exceptions "$d/probe.cpp" -o default.o; then echo DEFAULT_OK; else echo DEFAULT_FAILED; fi
"$cc" "${args[@]}" -fexceptions "$d/probe.cpp" -o probe.o
xtensa-esp32s3-elf-nm -S --radix=d probe.o | grep '_bytes'
xtensa-esp32s3-elf-size feeding.o dispense.o probe.o
