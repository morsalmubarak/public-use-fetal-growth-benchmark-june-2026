# Public-Use Fetal-Growth Benchmark

This repository contains a reproducible public-data benchmark for comparing
birthweight-for-gestational-age deviation metrics against fetal and
birth-cohort linked infant mortality surfaces. The project uses public National
Center for Health Statistics (NCHS) natality, linked birth/infant-death, and
fetal-death files, with CDC WONDER exports and public fetal-growth standards as
cross-checks and reference comparators.

The manuscript evaluates empirical p10/p90 growth zones, compact log-cubic
expected-size residuals, a Binary Cellular Analysis (BCA) proxy residual based
on a framework described by Michaelson and coauthors, and flexible
birthweight-surface benchmarks. The BCA implementation is an equation-level,
dimensionless biomass proxy; it is not interpreted as a direct cell-count
measurement, mechanistic proof, or clinical replacement for existing standards.

## Repository Scope

Reported manuscript outputs are derived from public source files and
deterministic analysis scripts. No simulated, invented, manually typed, or
placeholder outcome data are used in reported analyses.

Large raw public-use files are excluded from the Git repository by `.gitignore`.
They can be downloaded from the source manifest and regenerated locally.

## Main Files

- `manuscript/main.tex`: formal manuscript and single main report.
- `manuscript/supplement.tex`: supplementary tables, figures, and provenance.
- `docs/provenance/complete_analysis_audit_trail.md`: source-to-result audit
  trail.
- `docs/provenance/public_release_manifest_20260603.csv`: SHA-256 manifest for
  files intended for public GitHub/Streamlit release.
- `docs/provenance/source_to_result_map.csv`: artifact-level map from source
  data to manuscript tables, figures, and dashboard outputs.
- `docs/provenance/public_audit_protocol.md`: step-by-step external audit
  protocol.
- `docs/provenance/deployment_receipts_template.md`: template for recording
  public repository, static-page, dashboard, and archive evidence after
  deployment.
- `docs/provenance/author_contribution_evidence_template.md`: template for
  documenting author contributions using dated evidence.
- `docs/provenance/final_release_verification_report.md`: local verification
  receipt for package checks, headline metric sources, and deliverable ZIP
  hashes.
- `docs/provenance/release_package_assembly_protocol.md`: formal assembly and
  verification protocol for the Overleaf, submission, GitHub/Streamlit, and
  package-hash deliverables.
- `docs/provenance/work_history_evidence_policy.md`: evidence rules for any
  work-history or independent-contribution claims.
- `docs/github_streamlit_deployment.md`: GitHub and Streamlit publication
  guide.
- `docs/github_pages_deployment.md`: GitHub Pages static audit-page guide.
- `docs/index.html`: static public audit landing page for GitHub Pages.
- `docs/manuscript/`: manuscript mirror used by the static GitHub Pages page.
- `docs/auditor_quick_start.md`: concise auditor review guide.
- `PUBLICATION_CHECKLIST.md`: final GitHub, Streamlit, and manuscript
  publication checklist.
- `RELEASE_NOTES_2026-06-03.md`: release scope and interpretation boundaries.
- `scripts/run_expanded_public_data_analysis.py`: primary deterministic
  analysis pipeline.
- `scripts/run_public_release_audit.py`: lightweight public-release audit used
  by GitHub Actions and local package checks; verifies required files,
  manifest hashes, dashboard assets, static-page links, and absence of raw ZIPs
  or cache files in release packages.
- `scripts/verify_manuscript_claims.py`: manuscript claim verifier that checks
  headline counts, rate ratios, validation metrics, and interpretation-boundary
  statements against generated public-release tables.
- `streamlit_app.py`: public-facing multi-page audit dashboard (Plotly charts,
  downloadable CSVs, in-app release verification).
- `pages/`: Streamlit subpages for overview, interactive explorer, model
  benchmarks, and provenance.
- `docs/index.html`: static public audit landing page for GitHub Pages.
- `docs/public_research_portfolio.md`: concise portfolio summary for reviewers.
- `docs/public_urls.json`: canonical public URLs for repository, Pages, and
  Streamlit (update after deployment).
- `Makefile`: one-command audit, verify, manifest, and dashboard targets.
- `app_data/` and `app_assets/`: lightweight dashboard copies of generated
  summary tables and figures.

## Reproducibility

1. Download public source files:

```bash
python3 scripts/download_public_data.py --include-large --jobs 4
```

2. Add CDC WONDER exports following:

```text
docs/WONDER_EXPORTS.md
```

3. Check file availability and ZIP integrity:

```bash
python3 scripts/check_public_data_package.py
python3 scripts/check_zip_integrity.py
```

4. Regenerate the analysis:

```bash
python3 scripts/run_expanded_public_data_analysis.py
python3 scripts/convert_audit_trail_to_latex.py
python3 scripts/verify_manuscript_claims.py
python3 scripts/generate_release_manifest.py
python3 scripts/generate_final_verification_report.py
```

For an external review path, use:

```text
docs/provenance/public_audit_protocol.md
```

For the lightweight public GitHub/Streamlit release, run:

```bash
python3 scripts/run_public_release_audit.py
```

For the final outer deliverable ZIP archives, run:

```bash
python3 scripts/verify_final_packages.py
```

## Public Surfaces

| Surface | URL |
|---------|-----|
| GitHub repository | https://github.com/morsalmubarak/public-use-fetal-growth-benchmark |
| GitHub Pages audit portal | https://morsalmubarak.github.io/public-use-fetal-growth-benchmark/ |
| Streamlit dashboard | https://public-use-fetal-growth-benchmark-mchf4ynlunqxyguja4viy3.streamlit.app/ |

After deployment, record actual URLs and commit SHAs in
`docs/provenance/deployment_receipts_template.md`.

## Public Dashboard

The repository also includes a static GitHub Pages audit landing page at:

```text
docs/index.html
```

After publishing the repository, GitHub Pages can be configured to serve the
`/docs` folder. The static page provides a concise public audit entry point and
links to the manuscript, supplement, source manifest, source-to-result map, and
release receipts. The `docs/manuscript/` mirror is included so those links work
inside the published Pages tree.

The Streamlit dashboard can be run locally with:

```bash
streamlit run streamlit_app.py
```

For Streamlit Community Cloud, publish this repository to GitHub, then select
`streamlit_app.py` as the app entry point. The dashboard uses the lightweight
`app_data/` and `app_assets/` files so it can render without hosting restricted
or large raw public-use ZIP files.

## Authorship And Integrity

The manuscript author is Morsal Mubarak. The repository is structured so that
auditors can inspect source manifests, field maps, hash files, count-flow
tables, code, figures, and table-generation lineage. Statements about author
contribution should reflect the actual work performed and should not be
expanded beyond the evidence documented in the repository.

After public deployment, complete
`docs/provenance/deployment_receipts_template.md` with actual URLs, commit
SHAs, archive identifiers, and check dates. Do not infer a project timeline from
a final upload alone.
