#!/bin/bash
set -eu
b=firmware/petfeeder/build/deploy-act03
s=firmware/petfeeder/build/act03/components/servo
cp tools/act03/{usb_r2.cpp,capture.cpp,fence.hpp} "$s/"
for p in 2 3; do
 echo "#define PROFILE $p" >"$s/variant.hpp"
 cmake --build "$b" --parallel 16
 cp "$b"/petfeeder.{elf,bin,map} "$b/$p/"
 cmp "$b/partition_table/partition-table.bin" firmware/petfeeder/build/deploy-act02c/partition_table/partition-table.bin
 xtensa-esp-elf-size "$b/$p/petfeeder.elf"
done
