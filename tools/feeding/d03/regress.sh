#!/usr/bin/env bash
# Supply extracted ACT06 ADDENDUM-02 and a fresh destination.
set -eu
d=$(cd "$(dirname "$0")" && pwd)
a=$(realpath "$1")
(
cd "$a"
sha256sum -c <<'HASHES'
75a827ac5303968e3615851e5873f44c27f7d689bc80b1de50d7f7984c8043ac  actuator_adapter.hpp
b1b713b31c861ee6d1e9f3bb6cd92ac76cae7159e44ed1814f2ca0722939e86e  actuator_port.hpp
6295e7d7c4f4e1caa9cb6f7ccf9cdb58d68f80cb38c1c99161bf101f897f9b47  transactions.hpp
HASHES
)
mkdir "$2"
cd "$2"
bash "$d/build.sh" "$a" runner
timeout 180 python3 -B "$d/verify.py"
