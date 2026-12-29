#!/bin/sh
# No forwarding of arbitrary backend flags or cloud configuration.
set -eu
umask 077
cd "$(dirname "$0")"
: "${D01_HOST:?Set D01_HOST to the trusted D01 simulation directory}"
: "${D01_DB:?Set D01_DB to an isolated absolute SQLite file}"
case "$D01_DB" in /*) ;; *) echo "Absolute database path required" >&2; exit 2;; esac
case "$#" in
    0) ;;
    1) [ "$1" = --fault ] || exit 2 ;;
    *) exit 2 ;;
esac
unset ONENET_AUTHORIZATION ONENET_PRODUCT_ID ONENET_DEVICE_NAME
exec python3 -B -m backend.server --mode REPLAY --d01-weights \
  --d01-host "$D01_HOST" --db "$D01_DB" --host 127.0.0.1 --port 8766 "$@"
