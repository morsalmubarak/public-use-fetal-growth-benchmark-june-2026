# Public Data Package

This package tracks every public dataset required for the fetal-growth benchmark manuscript.

## Direct Downloads

The direct downloads are listed in `docs/provenance/public_data_manifest.csv` and can be fetched with:

```bash
python3 scripts/download_public_data.py --include-large
```

Direct groups:

- `nchs_natality`: U.S. birth public-use ZIPs and user guides for 2016-2024.
- `nchs_linked_birth_infant_death`: period/cohort linked files and guides from 2017 period/2016 cohort through 2024 period/2023 cohort.
- `nchs_fetal_death`: U.S. fetal-death ZIPs with cause-of-death fields and guides for 2014-2024.
- `reference_intergrowth`: fetal biometry tables, EFW calculator, R script document, and EFW equations.
- `reference_who`: WHO fetal-growth supporting spreadsheet and related supplemental files from PLOS Figshare.
- `reference_nichd`: NICHD EFW calculator R-code PDF and percentile-range PDF.

## Manual WONDER Exports

CDC WONDER exports are described in `docs/WONDER_EXPORTS.md`. They should be saved under `data/raw/cdc_wonder_exports/`.

## Conceptual And Reference Literature

Grantz, BCA, and fetal-growth standard references are cited in the manuscript bibliography. Local copies of source PDFs, when present, are not treated as outcome data and should not replace formal citations.

## Data-Use Constraints

Use all NCHS and CDC WONDER data only for health statistical reporting and analysis. Do not attempt re-identification. Do not publish suppressed or small-cell counts that violate NCHS restrictions.
