# Data Authenticity Audit

Audit date: 2026-05-17

This audit documents whether the stage-1 figures, tables, and manuscript values
come from public source data rather than fabricated, simulated, or placeholder
data.

## Bottom Line

The current stage-1 figures and tables are derived from CDC WONDER aggregate
exports stored in `data/raw/cdc_wonder_exports/`. The analysis was rerun from
those raw exports on 2026-05-17 and reproduced the manuscript counts:

- Natality surface: 9,890 cleaned cells representing 32,351,813 singleton live
  births.
- Linked birth-infant death surface: 3,091 cleaned cells representing 109,899
  infant deaths.
- Fetal death surface: 5,350 cleaned cells representing 179,349 fetal deaths.

No fabricated, random, simulated, synthetic, dummy, mock, or placeholder data
generation was found in the analysis script or manuscript/output directories.

## Raw Files Used For Stage-1 Figures And Tables

The stage-1 analysis script reads these raw CDC WONDER tab-delimited exports:

- `data/raw/cdc_wonder_exports/natality_expanded_2016_2024_ga_bw_sex_singletons.txt`
- `data/raw/cdc_wonder_exports/linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons.txt`
- `data/raw/cdc_wonder_exports/fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons.txt`

The script used to generate all stage-1 figures and tables is:

- `scripts/run_wonder_analysis.py`

The script directly reads the raw CDC WONDER exports, cleans unknown or unstated
gestational-age/weight cells, derives weighted growth summaries and residuals,
and writes the processed Parquet files, CSV tables, LaTeX table fragments, and
PNG figures.

## Public Source Package

The broader project data package also includes direct public-use files and
reference standards listed in:

- `docs/provenance/public_data_manifest.csv`

The local package check returned:

```text
Required items missing: 0
```

The direct NCHS ZIP files were checked with `scripts/check_zip_integrity.py`.
The integrity report returned:

```text
SUMMARY ok=28 fail=0
```

## Important Scope Note

The current stage-1 manuscript figures and tables are based on CDC WONDER
aggregate data only. The direct record-level NCHS ZIP files, INTERGROWTH, WHO,
and NICHD reference files are present in the project for the next analysis
stage, but they are not yet the basis of the current stage-1 plotted results.

## Hashes

SHA-256 hashes for the raw WONDER exports, analysis script, generated figures,
generated tables, and LaTeX table fragments are stored in:

- `docs/provenance/analysis_file_hashes_sha256.txt`

These hashes allow the current analysis inputs and outputs to be checked for
accidental modification.
