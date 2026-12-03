#!/bin/sh
set -eu
api="${API_BASE_URL:-/api}"
if ! printf '%s' "$api" | grep -Eq '^/([a-zA-Z0-9_/-]*[a-zA-Z0-9_-])?$' || [ "${api#//}" != "$api" ]; then
    echo "API_BASE_URL must be a same-origin path" >&2
    exit 1
fi
printf 'window.__CONFIG__ = { apiBase: "%s" };\n' "$api" > /tmp/ui-config.js
exec nginx -g 'daemon off;'
