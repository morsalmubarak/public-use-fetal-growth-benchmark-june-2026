#!/usr/bin/env bash
# Publish the public-use fetal-growth benchmark to GitHub.
# Run from repository root after reviewing staged files.
set -euo pipefail

REPO_NAME="${REPO_NAME:-public-use-fetal-growth-benchmark}"
GITHUB_USER="${GITHUB_USER:-sadiqmubarak2008-lang}"
REMOTE="https://github.com/${GITHUB_USER}/${REPO_NAME}.git"

echo "==> Running release checks"
python3 scripts/run_public_release_audit.py
python3 scripts/verify_manuscript_claims.py
python3 scripts/generate_release_manifest.py

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  git init
  git branch -M main
fi

if git remote get-url origin >/dev/null 2>&1; then
  echo "==> origin already set: $(git remote get-url origin)"
else
  git remote add origin "${REMOTE}"
fi

echo ""
echo "Next steps (require GitHub authentication on your machine):"
echo "  1. Create an empty public repository named: ${REPO_NAME}"
echo "     https://github.com/new"
echo "  2. Push this branch:"
echo "       git push -u origin main"
echo "  3. Enable GitHub Pages:"
echo "     Settings → Pages → GitHub Actions (workflow deploy-pages.yml)"
echo "     OR deploy from branch main, folder /docs"
echo "  4. Deploy Streamlit Community Cloud:"
echo "     https://share.streamlit.io → New app → ${GITHUB_USER}/${REPO_NAME}"
echo "     Main file: streamlit_app.py"
echo "  5. Record URLs in docs/provenance/deployment_receipts_template.md"
echo ""
