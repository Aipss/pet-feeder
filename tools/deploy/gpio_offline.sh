#!/usr/bin/env bash
set -e -o pipefail
# Run at project root in ESP-IDF v5.5.4 export environment.
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
idf.py --version
sha256sum -c logs/{r3,r3-history,r3-211553,r3-field-221623,client2}.sha256 >/dev/null
python -B logs/r3-211553-verify.py | cmp - logs/r3-211553.txt
python -B logs/r3-field-221623-verify.py | cmp - logs/r3-field-221623.txt
echo 'PASS logs, hashes and frame replay'
python -B tools/deploy/gpio_investigate.py
b=firmware/petfeeder/build/deploy-H05-B1-PWR-R3
sha256sum "$b"/{petfeeder.elf,petfeeder.bin,petfeeder.map,sdkconfig}
grep -E '^CONFIG_(ESP_DEFAULT_CPU_FREQ_MHZ=|FREERTOS_HZ=|PF_R)|CONFIG_PM_ENABLE |CONFIG_PF_R2_DRY ' "$b/sdkconfig"
grep -E "4037bb44|3fc9eb38|4213ad10"  "$b/petfeeder.map"
xtensa-esp-elf-objdump -dC "$b/petfeeder.elf" |awk '/^[0-9a-f]+ </ {p=($0~/petfeeder::bench::|<gpio_(config|output_enable|output_disable|get_level|set_level)>|<rtc_gpio_deinit>|<app_main>/)} p' >"$t/dis"
cmp "$t/dis" logs/H05-B1-PWR-R3-gpio.asm
echo 'PASS exact objdump vs archived R3 assembly'
sed -n '1,53p;330,336p;/^4037c7e3:/,/^4037c7fc:/p;2542,2564p' "$t/dis"
xtensa-esp-elf-objdump -d --start-address=0x42136e50 --stop-address=0x42137e38 "$b/petfeeder.elf" | sed -n "7,57p;350,355p;/^421379f8:/,/^42137a11:/p"
for pc in 4037bbba 4037bbbf 4037bbc4 4037bbd2 4037c7f5 421385f1 421385fc 42136eb6 42137a0a; do
  xtensa-esp-elf-addr2line -ipfaC -e "$b/petfeeder.elf" "$pc"
done
ctest --test-dir firmware/petfeeder/build/host-r3 -R '^r3_' --timeout 10 --output-on-failure
xtensa-esp32s3-elf-gcc -Os -S -fstack-usage -o "$t/read.s" tools/deploy/gpio_read_cost.c
cat "$t/read.s" "$t/read.su"
grep -q 'rsr.ccount' "$t/read.s"
