# Final Release Verification Report

Prepared: 2026-06-09

## Purpose

This report records the local verification status of the manuscript,
supplement, audit trail, public dashboard files, release manifests,
and data-package availability. It is a
deterministic packaging receipt, not a substitute for public repository
or dashboard deployment receipts.

## Verification Summary

- Public release validator: pass.
- Public release manifest rows: 156.
- Public release manifest SHA-256 verification: included in validator.
- Final verification report hash policy: not listed in the release manifest to avoid circular hashing.
- Required source files missing from current local folder: 0.
- Source-file availability note: All required source files listed in the manifest are present in this local folder.
- Raw ZIP integrity receipt: SUMMARY ok=28 fail=0.
- Required release-manifest entries missing: 0.

## Local Data Manifest Group Counts

|source_group|manifest_rows|
|---|---|
|cdc_wonder_manual|4|
|nchs_fetal_death|22|
|nchs_linked_birth_infant_death|16|
|nchs_natality|18|
|reference_intergrowth|18|
|reference_nichd|2|
|reference_who|6|

## Headline Growth-Zone Metrics

These values are read from `app_data/growth_zone_rate_ratios.csv`.

|outcome|zone|rate_per_1000|rate_ratio|
|---|---|---|---|
|Cohort infant death|Above empirical p90|3.131|1.025|
|Cohort infant death|Below empirical p10|10.522|3.445|
|Fetal death|Above empirical p90|3.249|1.315|
|Fetal death|Below empirical p10|12.885|5.213|

## Temporal Validation Metrics

These values are read from `app_data/temporal_validation.csv`.

|outcome|model|validation_years|weighted_auc|brier|
|---|---|---|---|---|
|Cohort infant death|GA + log residual|2021-2023|0.777|0.00002699|
|Cohort infant death|GA + BCA residual|2021-2023|0.777|0.00002681|
|Cohort infant death|GA + BW surface|2021-2023|0.779|0.00002126|
|Fetal death|GA + log residual|2022-2024|0.879|0.00002430|
|Fetal death|GA + BCA residual|2022-2024|0.879|0.00002333|
|Fetal death|GA + BW surface|2022-2024|0.882|0.00003532|

## Deliverable Package Hashes

Final ZIP archive hashes are recorded outside the ZIP archives to
avoid self-referential hashes. Current package-hash receipt:
`deliverables/final_package_hashes_20260604.csv`.
The receipt can be verified from the full project root with
`python3 scripts/verify_final_packages.py`.

## External Evidence Still To Complete

- Public repository URL, commit SHA, and release tag.
- Static audit-page URL and link-check receipt.
- Dashboard URL and deployed commit receipt.
- Optional archive DOI or persistent repository identifier.
- Evidence-based author-contribution review, if required by an
  external reviewer or competition-style submission.

These fields should be completed in
`docs/provenance/deployment_receipts_template.md` and
`docs/provenance/author_contribution_evidence_template.md` only
after the corresponding public facts exist.
