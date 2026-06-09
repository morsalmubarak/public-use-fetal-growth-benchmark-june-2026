# Public Research Portfolio Summary

Prepared for reviewers, admissions readers, and external auditors who need a
concise overview before opening the full manuscript or dashboard.

## Project Title

A Reproducible Public-Data Benchmark of Birthweight-for-Gestational-Age
Deviations and Infant/Fetal Mortality Risk

## Author

Morsal Mubarak

## One-Sentence Summary

This project converts raw U.S. public vital-statistics files into an auditable
national benchmark that compares fetal-growth deviation metrics against separate
birth-cohort infant and delivery-based fetal mortality surfaces.

## Why This Matters

Most public perinatal analyses start from preprocessed summary tables. This
project instead streams fixed-width NCHS natality, linked birth–infant death,
and fetal-death records directly from public ZIP archives, documents every
denominator choice, and makes regeneration possible from published scripts and
manifests.

## Scale

- 33,589,282 natality records parsed
- 29,950,846 birth-cohort denominator records
- 143,079 cohort-filtered infant-death records
- 498,185 fetal-death source records
- 19,166 harmonized model-ready aggregate cells

## Core Scientific Contributions

1. **Reproducible public-data pipeline** from raw NCHS files to manuscript tables,
   figures, and dashboard outputs with SHA-256 release receipts.
2. **Endpoint separation** of birth-cohort linked infant mortality,
   period-linked sensitivity, and delivery-based fetal mortality within one
   auditable framework.
3. **Endpoint-specific finding:** above-p90 cells show modest cohort infant
   mortality elevation (RR 1.025) but clearer fetal mortality elevation (RR 1.315).
4. **Model benchmarking:** empirical p10/p90 zones, log-cubic residuals, a BCA
   proxy residual, and flexible birthweight-surface models compared with temporal
   validation, calibration, and decision-curve summaries.
5. **External alignment** with WHO, INTERGROWTH-21st, and NICHD reference
   materials as comparators, not clinical ranking.

## Computational Methods Highlights

- Streaming fixed-width parsing from public ZIP archives (no manual typing of
  outcome counts)
- Sex-specific expected-size models (log-cubic baseline and BCA proxy equation)
- Aggregate-cell grouped-binomial generalized linear models with denominator weights
- Temporal train/test splits (cohort infant 2016–2020 train / 2021–2023 test;
  fetal 2016–2021 train / 2022–2024 test)
- Leave-one-year-out validation, calibration deciles, and decision-curve summaries
- CDC WONDER aggregate exports as stage-1 cross-checks

## Public Verification Surfaces

| Surface | Purpose |
|---------|---------|
| GitHub repository | Code, manuscript source, provenance manifests |
| GitHub Pages (`docs/index.html`) | Static audit portal with headline findings |
| Streamlit dashboard | Interactive tables, Plotly charts, downloadable CSVs |
| Release manifest | SHA-256 hashes for every public-release file |

URLs are recorded in `docs/public_urls.json` and should be copied into
`docs/provenance/deployment_receipts_template.md` after deployment.

## Interpretation Boundaries (Important)

- BCA is a **proxy-equation benchmark**, not direct cell counting or mechanistic proof.
- Fetal mortality surfaces are **delivery-based**, not fetuses-at-risk hazards.
- Race/ethnicity tables are **descriptive stratification**, not genetic explanation.
- Results are **aggregate-cell associations**, not individual-level causal claims.

## Suggested Review Path (15 minutes)

1. Read this summary and the manuscript abstract in `manuscript/main.tex`.
2. Open the Streamlit dashboard Overview and Model Benchmarks tabs.
3. Spot-check counts in `app_data/count_flow.csv` against Table 1 in the manuscript.
4. Run `python3 scripts/run_public_release_audit.py` (no raw ZIPs required).
5. Optional full regeneration: follow `docs/provenance/public_audit_protocol.md`.

## Citation

See `CITATION.cff` for repository metadata. Cite the manuscript and repository
release when referencing this work.
