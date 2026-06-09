# Auditor Quick Start

Prepared: 2026-06-03

## One-Paragraph Project Description

This project is a reproducible public-use NCHS aggregate-cell benchmark for
birthweight-for-gestational-age deviation metrics and fetal/birth-cohort infant
mortality surfaces. The primary infant endpoint uses birth-cohort linked infant
death data. Period-linked infant mortality is retained as a sensitivity
endpoint. Fetal death analyses are delivery-based gestational-age/weight-band
surfaces, not prospective fetal survival hazards. The BCA component is a
dimensionless proxy-equation benchmark based on a framework described by
Michaelson and coauthors; it is not interpreted as direct cell-count
measurement or biological validation.

## Fast Audit Path

1. Read `README.md`.
2. Inspect `docs/provenance/public_data_manifest.csv`.
3. Inspect `docs/provenance/complete_analysis_audit_trail.md`.
4. Inspect `docs/provenance/public_release_manifest_20260603.csv`.
5. Run:

```bash
python3 scripts/check_public_data_package.py
python3 scripts/check_zip_integrity.py
python3 scripts/run_expanded_public_data_analysis.py
```

6. Compare regenerated outputs with:

```text
outputs/expanded_tables/
manuscript/tables/
manuscript/figures/
docs/provenance/expanded_analysis_hashes_sha256.txt
```

## What To Verify

- Source URLs and file groups are documented.
- Fixed-width field positions are documented.
- Cohort infant and fetal denominators are separated.
- Period-linked weighted infant deaths are labeled as sensitivity analyses.
- BCA parameters are labeled as public-data curve-fit quantities.
- No simulated, invented, manually typed, or placeholder outcome values appear
  in reported manuscript results.

## What Not To Infer

The repository does not establish individual-level causality, clinical
superiority, fetal-growth mechanism, or a prospective fetuses-at-risk survival
hazard. These limitations are part of the formal interpretation.
