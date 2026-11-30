#!/usr/bin/env bash
# Stage 5: protect `main` AFTER the bootstrap push. Needs `gh auth login` as a repo admin.  Usage: scripts/apply_branch_protection.sh <owner>/<repo> [salman-login]
set -euo pipefail
REPO="${1:?owner/repo}"
[ -n "${2:-}" ] && gh api -X PUT "repos/$REPO/collaborators/$2" -f permission=push
gh api -X PUT "repos/$REPO/branches/main/protection" --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["ownership-guard", "lint", "mypy", "verdict-tests", "ui-component-tests", "retrieval-gate", "docker-build-and-trivy", "manifest-validation"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": true
  },
  "restrictions": null,
  "required_linear_history": true,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_conversation_resolution": true
}
JSON
gh api "repos/$REPO/branches/main/protection" --jq '{checks: .required_status_checks.contexts, strict: .required_status_checks.strict, codeowners: .required_pull_request_reviews.require_code_owner_reviews, linear: .required_linear_history, admins: .enforce_admins.enabled}'
