#!/usr/bin/env bash
# Reads git history and GitHub PRs so docs/contribution_table.md provably matches reality.
# Usage: scripts/contribution_report.sh   (needs `git`; PR sections need `gh auth login`)
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== commits per author (git shortlog) =="
git shortlog -sne --all
echo
echo "== files touched per author =="
git log --all --format='%an' --name-only | awk 'NF && !/ /{f[$0]++} /^[A-Za-z]/ && / /{a=$0}' >/dev/null 2>&1 || true
for a in $(git log --all --format='%an' | sort -u | tr ' ' '_'); do
  n=$(git log --all --author="$(echo "$a" | tr '_' ' ')" --name-only --format= | sort -u | wc -l)
  echo "$a: $n distinct files"
done
if command -v gh >/dev/null 2>&1; then
  echo; echo "== PRs authored (merged) =="
  gh pr list --state merged --json number,title,author,mergedAt --limit 200 --jq '.[] | "#\(.number) \(.author.login) \(.title)"'
  echo; echo "== PR reviews given =="
  for n in $(gh pr list --state merged --json number --limit 200 --jq '.[].number'); do
    gh pr view "$n" --json reviews --jq '.reviews[] | "#'"$n"' \(.author.login) \(.state)"'
  done
else
  echo "(gh not installed: PR authored/reviewed columns must be filled from the GitHub UI)"
fi
