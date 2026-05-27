#!/usr/bin/env bash
# Create public GitHub repo and push (requires: gh auth login)
set -euo pipefail
cd "$(dirname "$0")"

REPO_NAME="${1:-fleet-dashboard}"

if ! command -v gh >/dev/null 2>&1; then
  echo "Install GitHub CLI: brew install gh"
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "Log in first: gh auth login"
  exit 1
fi

python3 fleet_dashboard.py
git add -A
if ! git diff --staged --quiet; then
  git commit -m "Regenerate fleet_dashboard.html"
fi

gh repo create "$REPO_NAME" \
  --public \
  --source=. \
  --remote=origin \
  --push \
  --description "Self-contained fleet GPS dashboard (Python stdlib → single HTML file)"

echo ""
echo "Done: $(gh repo view --json url -q .url)"
