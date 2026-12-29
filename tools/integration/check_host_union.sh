#!/usr/bin/env bash
# Resolve only the two append-only CMake test blocks in a disposable source export.
set -euo pipefail
out=$(realpath -m "${1:?new output required}")
cd "$(dirname "$0")/../.."
mkdir "$out"
b=081bd3bc4268980562fe20fa5d2c93c455711a2d
c=d5a98e77aa56081ac4790a7d4559ea12b03b19f3
f=firmware/petfeeder
testfile=$f/tests/CMakeLists.txt
base=$(git merge-base "$b" "$c")
test "$(comm -12 <(git diff --name-only "$base" "$b" | sort) <(git diff --name-only "$base" "$c" | sort))" = "$testfile"
git archive "$c" "$f" tools | tar -x -C "$out"
git archive "$b" "$f/components/behavior_core" "$f/tests/behavior_test.cpp" | tar -x -C "$out"
git show "$base:$testfile" > "$out/original"
git show "$b:$testfile" > "$out/vision"
python3 -B - "$out" "$testfile" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
target = root / sys.argv[2]
original = (root/'original').read_bytes()
vision = (root/'vision').read_bytes()
cloud = target.read_bytes()
if not (vision.startswith(original) and cloud.startswith(original)):
    raise SystemExit('Expected append-only test changes')
target.write_bytes(cloud + vision[len(original):])
PY
cmake -S "$out/$f/tests" -B "$out/host" -DCMAKE_BUILD_TYPE=Release
cmake --build "$out/host" -j 6
ctest --test-dir "$out/host" --timeout 15 --output-on-failure
