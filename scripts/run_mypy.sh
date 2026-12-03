#!/usr/bin/env bash
# Each service has its own `src` package, so mypy runs once per service (avoids duplicate-module errors).
set -euo pipefail
cd "$(dirname "$0")/.."
rc=0
for d in services/*/src; do
  [ -d "$d" ] || continue
  [ -n "$(find "$d" -type f \( -name '*.py' -o -name '*.pyi' \) -print -quit)" ] || continue
  echo "mypy $d"; (cd "$(dirname "$d")" && mypy --config-file ../../mypy.ini src) || rc=1
done
mypy --config-file mypy.ini scripts schemas || rc=1
exit $rc
