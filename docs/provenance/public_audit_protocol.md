# Public Audit Protocol

Prepared: 2026-06-04

## Purpose

This protocol gives an external reviewer a reproducible path for checking the
public-data manuscript package. It focuses on data provenance, deterministic
analysis, endpoint definitions, and interpretation boundaries.

## Minimum Audit Path

1. Review the repository landing page: `README.md`.
2. Review the public data manifest:
   `docs/provenance/public_data_manifest.csv`.
3. Review the source-to-result map:
   `docs/provenance/source_to_result_map.csv`.
4. Review the complete audit trail:
   `docs/provenance/complete_analysis_audit_trail.md`.
5. Confirm public-release hashes:
   `docs/provenance/public_release_manifest_20260603.csv`.
6. Review the package assembly protocol:
   `docs/provenance/release_package_assembly_protocol.md`.
7. Inspect the final local verification receipt:
   `docs/provenance/final_release_verification_report.md`.
8. Verify headline manuscript claims against generated tables:

```bash
python3 scripts/verify_manuscript_claims.py
```

9. Run the lightweight public-release check:

```bash
python3 scripts/run_public_release_audit.py
```

For lightweight public-release folders, this check also rejects raw ZIP files,
partial downloads, Python bytecode/cache files, local source PDFs, extracted
codebooks, and internal project-guidance folders.

## Full Reproduction Path

The full reproduction path requires the large public-use source files listed in
the manifest.

```bash
python3 scripts/check_public_data_package.py
python3 scripts/check_zip_integrity.py
python3 scripts/run_expanded_public_data_analysis.py
python3 scripts/convert_audit_trail_to_latex.py
python3 scripts/verify_manuscript_claims.py
python3 scripts/generate_release_manifest.py
python3 scripts/generate_final_verification_report.py
```

After regeneration, compare:

- `outputs/expanded_tables/`
- `manuscript/tables/`
- `manuscript/figures/`
- `docs/provenance/expanded_analysis_hashes_sha256.txt`
- `docs/provenance/public_release_manifest_20260603.csv`

## Endpoint Checks

| Endpoint | Required audit check |
|---|---|
| Birth-cohort infant mortality | Confirm cohort-linked numerator and denominator cells are used for the primary infant endpoint. |
| Period-linked infant mortality | Confirm period-linked weighted deaths are labeled as a sensitivity endpoint and use the public record-weight field. |
| Fetal mortality | Confirm fetal surfaces are delivery-based gestational-age/weight-band mortality surfaces using live births plus fetal deaths, not prospective fetal survival hazards. |
| Growth zones | Confirm p10/p90 thresholds are sex- and gestational-age-specific live-birth thresholds. |
| BCA proxy | Confirm the BCA implementation uses the dimensionless biomass proxy `N* = W/3500 g` and is not interpreted as literal cell count. |

## Arithmetic Checks

Recommended spot checks:

- Rate per 1,000 equals events divided by denominator times 1,000.
- Rate ratios equal each group rate divided by the p10-p90 reference rate.
- Infant model rows use cohort denominators for primary analyses.
- Period-linked sensitivity rows clearly label non-integer weighted deaths.
- Fetal-death rows include fetal-only cells classified by sex/gestational-age
  live-birth p10/p90 thresholds.
- Calibration tables have observed rates equal to observed events divided by
  denominators.

## Interpretation Checks

The manuscript and public dashboard should not claim:

- individual-level causal inference,
- clinical replacement of existing fetal-growth standards,
- biological validation of BCA cellular mechanism,
- measured cell count or mitotic fraction,
- prospective fetuses-at-risk fetal survival hazards,
- unsupported work-history timelines.

## Public Deployment Checks

After public deployment, complete:

- `docs/provenance/deployment_receipts_template.md`
- `docs/provenance/author_contribution_evidence_template.md`

These templates should be filled with public URLs, commit SHAs, archive
identifiers, dated evidence, and reviewer names only after those facts exist.
