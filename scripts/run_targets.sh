#!/usr/bin/env bash
# Runs the pytest paths each stream registered in its own target file (blank lines and # comments ignored).
set -euo pipefail
cd "$(dirname "$0")/.."
for list in "$@"; do
  paths=$(grep -vE '^\s*(#|$)' "$list" || true)
  [ -z "$paths" ] && { echo "$list: no targets registered"; continue; }
  echo "== $list =="; echo "$paths"
  # shellcheck disable=SC2086
  pytest -q --import-mode=importlib $paths
done
