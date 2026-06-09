# Publication Checklist

## Before GitHub Publication

- Confirm `README.md` is the repository landing page.
- Confirm `CITATION.cff` contains the final repository URL.
- Confirm raw public-use ZIP files are not committed.
- Confirm local source PDFs are not committed.
- Confirm `.github/workflows/validate-public-release.yml` is present.
- Confirm `docs/index.html` is present for the GitHub Pages audit landing page.
- Confirm `docs/manuscript/main.tex`, `docs/manuscript/supplement.tex`, and
  `docs/manuscript/references.bib` mirror the current manuscript files.
- Confirm `docs/github_pages_deployment.md` documents the Pages settings.
- Confirm `docs/provenance/public_audit_protocol.md` is present.
- Confirm `docs/provenance/release_package_assembly_protocol.md` is present.
- Confirm `docs/provenance/deployment_receipts_template.md` is present and
  remains unfilled until public URLs and commit identifiers exist.
- Confirm `docs/provenance/author_contribution_evidence_template.md` is present
  for evidence-based author-contribution review.
- Run `python3 scripts/verify_manuscript_claims.py`.
- Run `python3 scripts/run_public_release_audit.py`.
- Run `python3 scripts/check_public_release.py`.
- After rebuilding final ZIP archives, run
  `python3 scripts/verify_final_packages.py`.
- Run `python3 scripts/generate_release_manifest.py`.
- Commit the regenerated `docs/provenance/public_release_manifest_20260603.csv`.

## Before GitHub Pages Deployment

- Confirm `docs/index.html` opens locally in a browser.
- Configure GitHub Pages to deploy from the verified release branch and `/docs`
  folder.
- After deployment, add the GitHub Pages URL to `README.md` and the manuscript
  Data Availability statement if it is intended as a public audit URL.
- Complete the static audit page section of
  `docs/provenance/deployment_receipts_template.md` using the actual deployed
  URL and check date.

## Before Streamlit Deployment

- Confirm `streamlit_app.py` is present at repository root.
- Confirm `requirements.txt` includes `streamlit`.
- Confirm `app_data/` contains generated dashboard CSV files.
- Confirm `app_assets/` contains generated dashboard figures.
- Deploy from the public GitHub repository using `streamlit_app.py` as the main
  file.
- Complete the dashboard section of
  `docs/provenance/deployment_receipts_template.md` using the actual app URL
  and deployed commit.

## Before Manuscript Submission

- Insert the final GitHub, Zenodo, OSF, or archive URL into the manuscript Data
  Availability statement.
- Complete repository and archive receipt fields using actual public URLs,
  commit SHAs, dates, and persistent identifiers.
- Confirm the author line is correct.
- Confirm the supplement and audit trail match the final release.
- Confirm `python3 scripts/verify_manuscript_claims.py` passes after any edit
  to headline results, endpoint labels, or interpretation-boundary language.
- Confirm BCA is described as a proxy-equation benchmark rather than
  mechanistic proof or clinical replacement.
- Confirm all source-data claims are supported by the public source manifest and
  audit trail.

## Ongoing Maintenance

- Use factual commit messages.
- Do not alter repository history to imply unsupported dates.
- Add future analyses through new commits and release notes.
- Preserve old release zips as snapshots when formally shared.
