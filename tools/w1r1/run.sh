set -eu
umask 077
K=$(cd "$(dirname "$0")" && pwd)
G=$(cd "$K/../.." && pwd)
export PYTHONPATH=$G/tools/vis03:$G/tools/vis05 TMPDIR=$PWD/tmp MPLCONFIGDIR=$PWD/tmp XDG_CACHE_HOME=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
mkdir -p tmp
c=$G/firmware/petfeeder/components
g++ -std=c++17 -O2 -I"$c/behavior_core" -I"$c/vision_core" -I"$c/system_state" "$G/tools/vis03/oracle.cpp" "$c/behavior_core/behavior.cpp" -o tmp/oracle
python3 "$K/readfield.py" "$1"
for tool in audit compare windows verify extra plots; do
 python3 "$K/$tool.py"
done
