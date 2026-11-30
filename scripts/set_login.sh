#!/usr/bin/env bash
# Usage: scripts/set_login.sh <ibrahim|salman> <github-login>
# Rewrites the login in OWNERSHIP.yml and .github/CODEOWNERS. Commit on a joint/* branch.
set -euo pipefail
member="${1:?member}"; login="${2:?github login}"
case "$member" in ibrahim|salman) ;; *) echo "member must be ibrahim|salman" >&2; exit 2;; esac
old=$(python - "$member" <<'EOF'
import sys, yaml
print(yaml.safe_load(open("OWNERSHIP.yml"))["logins"][sys.argv[1]])
EOF
)
sed -i "s/^  ${member}: .*/  ${member}: ${login}/" OWNERSHIP.yml
sed -i "s/@${old}\b/@${login}/g" .github/CODEOWNERS
echo "set ${member} -> ${login} (was ${old})"
