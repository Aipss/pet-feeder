#!/usr/bin/env bash
set -euo pipefail
d=$(cd "$(dirname "$0")" && pwd)
a=$(realpath "$1")
v=$(realpath "$2")
f=$(realpath "$3")
mkdir "$4"
cd "$4"
export PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=$PWD/mpl
mkdir -p evidence data/{simulation,derived} figures
bash "$d/../d03/regress.sh" "$a" "$PWD/reg" > evidence/d03
cp reg/{BUSINESS_SCENARIOS,RECOVERY_MATRIX}.csv data/simulation/
bash "$d/build.sh" "$a" "$v" experiment
python3 "$d/ledger.py" > evidence/ledger
python3 "$d/recompute.py" "$f" data/derived > evidence/recompute
python3 "$d/verify.py" > evidence/extra
python3 "$d/original.py" > evidence/act01
python3 "$d/figures.py"
cat evidence/{d03,extra}
