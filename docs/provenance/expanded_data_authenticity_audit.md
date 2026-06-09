# Expanded Analysis Data Authenticity Audit

Audit date: 2026-05-20

## Bottom Line

The expanded analysis is based on public source files already stored in the
project. The record-level NCHS files were streamed directly from their ZIP
archives and aggregated into analysis tables. No simulated, random, fake, mock,
manual, or placeholder outcome data were used.

## Public Files Used

The expanded public-data pipeline uses:

- NCHS natality public-use files, 2016-2024.
- NCHS linked birth-infant death denominator and numerator files, including
  user-created birth-cohort files for 2016-2023 cohorts and period-linked
  sensitivity files for 2017-2024 periods.
- NCHS fetal-death public-use files with cause of death, 2014-2024.
- CDC WONDER aggregate exports for natality, linked infant death, and fetal
  death, retained as the stage-1 cross-check layer.
- WHO fetal-growth chart spreadsheet.
- INTERGROWTH-21st fetal biometry PDFs and Hadlock EFW equation materials.
- NICHD fetal-growth percentile-range and calculator materials.
- Uploaded Michaelson, Grantz, and project-idea PDFs as conceptual/literature
  source documents.

The project-guidance PDFs stored under `docs/project_guidance/` were used as
protocol and manuscript-improvement instructions. They are not outcome data and
are not treated as evidence for any scientific result.

## Record Counts Reproduced By The Pipeline

The expanded extraction represented:

- 33,589,282 NCHS natality records.
- 29,633,197 period linked birth-infant death denominator records.
- 163,804 period linked infant-death numerator records.
- 29,950,846 cohort linked denominator records.
- 143,079 cohort-filtered linked infant-death numerator records in analyzable
  singleton cells.
- 498,185 fetal-death records.
- 32,448,118 analyzable singleton live births.
- 143,079 cohort linked singleton infant deaths in analyzable cells.
- 142,632 weighted period linked singleton infant deaths in analyzable cells,
  retained as sensitivity only.
- 222,075 singleton fetal deaths in analyzable cells.
- 19,166 model-ready joined year/sex/gestational-age/weight cells.
- 28,872,085 cohort-linked infant denominator births, 143,077 cohort infant
  deaths, 32,448,118 fetal-period natality births, 179,027 fetal deaths, and
  32,627,145 fetal-denominator observations in the model-ready joined
  analytic-cell CSV.
- 28,257 external fetal-growth standard rows.
- 10 local source PDFs, totaling 339 extracted pages.

## Important Technical Notes

- The 2017 linked birth-infant death ZIP uses a compression method not streamed
  by the system `unzip`; the pipeline uses `bsdtar` only for that archive.
- Linked infant-death birthweight is read from the linked-file imputed
  birthweight field at positions 512-515, not the natality DBWT field at
  positions 504-507.
- The fetal-death denominator used for risk surfaces is an aggregate denominator
  of fetal deaths plus matched live births in the same year, sex,
  gestational-age, and weight band. It is not a true fetuses-at-risk
  denominator. Because public aggregate data do not observe ongoing pregnancies
  at each gestational week, the fetal-death surface should be interpreted as a
  delivery-weight/gestational-age mortality surface, not as a true prospective
  fetuses-at-risk hazard.
- Primary infant mortality surfaces use user-created birth-cohort linked
  denominator and numerator cells. Period-linked weighted numerator cells are
  retained only as a sensitivity endpoint. The supplement includes a sensitivity
  analysis excluding sparse period-linked cells where weighted period deaths
  exceed the same-cell linked denominator.
- Fetal-death growth zones are assigned by comparing delivery-weight band
  midpoints with sex- and gestational-age-specific live-birth p10 and p90
  thresholds, including fetal-death cells with no same-cell live births.
- The direct BCA implementation is an equation-level public-data
  proxy using `N* = W / 3500 g`. It is not a literal cell-count measurement,
  mitotic-fraction measurement, or mechanistic validation of fetal growth
  biology.

## Reproducibility

Run:

```bash
python3 scripts/run_expanded_public_data_analysis.py
```

The script writes processed Parquet files, CSV tables, LaTeX table fragments,
figures, the expanded analysis report, and the expanded supplement.

SHA-256 hashes for the central expanded-analysis files are stored in:

- `docs/provenance/expanded_analysis_hashes_sha256.txt`
