#!/usr/bin/env bash
# Concatenates the two stream env fragments into a single example for the submission pack (stdout or $1).
set -euo pipefail
cd "$(dirname "$0")/.."
out="${1:-/dev/stdout}"
{
  cat .env.example
  echo; echo "# ---- stream A (Ibrahim) ----"; cat env/stream-a.env.example
  echo; echo "# ---- stream B (Salman) ----";  cat env/stream-b.env.example
} > "$out"
