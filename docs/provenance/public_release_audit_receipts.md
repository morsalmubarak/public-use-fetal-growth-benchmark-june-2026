# Public Release Audit Receipts

Prepared: 2026-06-03

## Purpose

This file records the public-release evidence that should accompany the
manuscript, supplement, audit trail, GitHub repository, and Streamlit dashboard.
It is designed to support independent review of the project without relying on
private messages, hidden files, or undocumented manual edits.

## Evidence Included In The Repository

| Evidence item | Location | Audit role |
|---|---|---|
| Public data manifest | `docs/provenance/public_data_manifest.csv` | Lists source URLs, local paths, source groups, and required status. |
| Data authenticity audit | `docs/provenance/expanded_data_authenticity_audit.md` | Documents public-data-only claims and no simulated outcome data. |
| Complete audit trail | `docs/provenance/complete_analysis_audit_trail.md` | Documents source files, parsing, filtering, model construction, tables, figures, and limitations. |
| SHA-256 hashes | `docs/provenance/expanded_analysis_hashes_sha256.txt` | Provides file hashes for generated manuscript artifacts. |
| Public release manifest | `docs/provenance/public_release_manifest_20260603.csv` | Provides SHA-256 hashes for lightweight files intended for GitHub/Streamlit release. |
| Source-to-result map | `docs/provenance/source_to_result_map.csv` | Maps headline artifacts to source groups, derived inputs, scripts/functions, and restrictions. |
| Work-history evidence policy | `docs/provenance/work_history_evidence_policy.md` | Defines what evidence can support work-history and independence statements. |
| Public audit protocol | `docs/provenance/public_audit_protocol.md` | Gives external reviewers a minimal and full reproduction path. |
| Deployment receipts template | `docs/provenance/deployment_receipts_template.md` | Records public repository, static-page, dashboard, and archive evidence after deployment. |
| Author contribution evidence template | `docs/provenance/author_contribution_evidence_template.md` | Documents author-role claims using dated evidence and reviewer statements. |
| Final release verification report | `docs/provenance/final_release_verification_report.md` | Records local validator status, manifest counts, headline metric sources, and package hashes. |
| Release package assembly protocol | `docs/provenance/release_package_assembly_protocol.md` | Defines package roles, inclusion and exclusion rules, assembly order, and required verification gates. |
| ZIP integrity check | `docs/provenance/zip_integrity_check.txt` | Records integrity checks for raw public ZIP files. |
| Primary analysis script | `scripts/run_expanded_public_data_analysis.py` | Regenerates processed tables, figures, manuscript files, and audit artifacts. |
| Manuscript claim verifier | `scripts/verify_manuscript_claims.py` | Checks headline counts, rate ratios, validation metrics, descriptive stratification rates, calibration claims, and interpretation-boundary language against generated artifacts. |
| Public release audit script | `scripts/run_public_release_audit.py` | Runs the lightweight package audit used for GitHub/Streamlit release validation, including manifest hashes, dashboard assets, static-page links, and forbidden public-artifact checks. |
| Audit conversion script | `scripts/convert_audit_trail_to_latex.py` | Converts the Markdown audit trail to a standalone LaTeX document. |
| Static audit page | `docs/index.html` | Provides a concise GitHub Pages landing page for public review. |
| Dashboard app | `streamlit_app.py` | Displays generated summary tables and figures for public review. |

## Claims Supported

- The reported fetal and infant mortality outputs are generated from public
  NCHS, CDC WONDER, WHO, INTERGROWTH-21st, NICHD, and cited literature sources.
- The analysis uses deterministic code and derived aggregate cells.
- The primary infant endpoint uses birth-cohort linked infant mortality.
- Period-linked weighted infant mortality is retained as a sensitivity endpoint.
- Fetal mortality surfaces are delivery-based weight-band/gestational-age
  surfaces, not prospective fetuses-at-risk survival hazards.
- The BCA implementation is a dimensionless proxy-equation benchmark, not a
  direct cell-count measurement or biological validation.

## Claims Not Supported

- The repository does not prove that any individual-level causal mechanism
  produced the observed mortality gradients.
- The repository does not prove that a BCA model should replace existing
  fetal-growth standards in clinical practice.
- The repository does not contain private clinical records, hidden geography
  linkage, or request-only ultrasound cohorts.
- The repository does not provide evidence for unsupported work-history claims. Any
  public timeline should be based on actual Git commits, file metadata, lab
  notebooks, dated exports, or dated archive deposits.

## Public Release Checklist

Before publishing:

1. Create a GitHub repository under the intended account.
2. Upload the code, manuscript files, lightweight dashboard data, and provenance
   files.
3. Do not upload raw public-use ZIP files if repository size or data-use terms
   make that inappropriate; provide the source manifest and downloader instead.
4. Confirm that `streamlit_app.py` runs from the GitHub repository.
5. Run `python3 scripts/verify_manuscript_claims.py` after any manuscript or
   headline-results edit.
6. Regenerate `docs/provenance/public_release_manifest_20260603.csv` after any
   final file edits.
7. Archive the release on Zenodo or OSF if a citable DOI is needed.
8. Insert the final GitHub/Zenodo/OSF URL into the manuscript Data Availability
   statement before journal submission.
9. Complete `docs/provenance/deployment_receipts_template.md` only after the
   public URLs, commit SHA, archive identifier, and deployment checks exist.

## Streamlit Cloud Deployment

Recommended settings:

- Repository: the public GitHub repository for this project.
- Branch: the final release branch.
- Main file path: `streamlit_app.py`.
- Python requirements: `requirements.txt`.

The dashboard uses `app_data/` and `app_assets/`, not the raw fixed-width source
files. It is therefore a public-facing summary dashboard rather than a full raw
data mirror.

## GitHub Pages Deployment

Recommended settings:

- Source: deploy from a branch.
- Branch: the final verified release branch.
- Folder: `/docs`.

The static page at `docs/index.html` provides a concise public audit landing
page and links to manuscript and provenance files. It does not generate new
analysis results.
