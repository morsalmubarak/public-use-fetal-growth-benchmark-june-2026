# Analysis Plan (Pre-Registration Style)

This is a pre-registration-style analysis plan for the public-use NCHS
birthweight-for-gestational-age growth-mortality benchmark. It states aims,
hypotheses, endpoints, and analytic specifications, and distinguishes
confirmatory from exploratory analyses. Because the public-use source files are
fixed and deterministic, every reported quantity is reproducible from the listed
scripts; a deviations log records changes made after the plan was drafted.

## Aim

Build a reproducible public-use NCHS aggregate-cell benchmark and use it to
characterize how birthweight-for-gestational-age deviations relate to fetal and
birth-cohort linked infant mortality, including cause-of-death architecture,
racial disparities, temporal stability, and growth-standard discrimination.

## Hypotheses

- **H1 (confirmatory, internal validity).** Cells below the empirical 10th
  birthweight-for-gestational-age centile have substantially higher mortality
  (rate ratio > 2) than the p10--p90 reference, for both cohort infant and fetal
  death.
- **H2 (confirmatory).** The growth-zone effect differs by endpoint: above the
  empirical 90th centile, the fetal-death rate ratio exceeds the cohort infant
  rate ratio (tested by ratio-of-rate-ratios and a zone x endpoint interaction).
- **H3 (exploratory, mechanistic).** The below-p10 and above-p90 mortality
  excess decomposes into distinct cause groups, with congenital anomalies
  dominating the below-p10 infant excess and haematologic/hydrops/infant-of-
  diabetic-mother causes dominating the above-p90 excess.
- **H4 (exploratory, equity).** A majority of the non-Hispanic Black versus White
  perinatal mortality gap is attributable to within-growth-zone risk rather than
  to differences in growth-zone distribution (Kitagawa decomposition).
- **H5 (exploratory, natural experiment).** The growth--mortality relationship is
  stable across pre-pandemic, pandemic, and post-pandemic periods.
- **H6 (exploratory, standards).** Population, customized, INTERGROWTH-21st, and
  WHO growth references discriminate perinatal mortality similarly (no standard
  is clearly superior on out-of-sample weighted AUC).
- **H7 (confirmatory, model comparison).** A BCA proxy residual discriminates
  mortality comparably to a log-cubic residual in held-out temporal validation
  (benchmark equivalence, not superiority).

## Primary Inputs

- NCHS natality files (live-birth distributions).
- NCHS period-cohort linked birth-infant death files (infant mortality).
- NCHS fetal-death cause-of-death files (stillbirth/fetal death).
- INTERGROWTH-21st, WHO, and NICHD fetal-growth standards.
- Cited BCA manuscripts/preprints for the proxy-equation structure.

## Cohort And Cells

- Singleton births or fetal deaths with usable sex, obstetric-estimate
  gestational age, and birthweight/delivery weight.
- Aggregate cell = unique (year, sex, completed gestational week, 100-g weight
  band). Primary analyses restrict to 24--42 completed weeks.
- Cohort infant analyses use birth-cohort linked denominator and two-year
  numerator files without applying the period record weight (RECWT). Period
  weighted cells are retained only as a sensitivity endpoint.

## Endpoints

- Primary: cohort infant mortality; delivery-based fetal mortality.
- Sensitivity: period-linked weighted infant mortality; fetuses-at-risk hazards.

## Pre-Specified Analyses

1. Empirical growth-zone rate ratios with log-scale 95% confidence intervals.
2. Grouped-binomial GLMs (GA only; GA + p10/p90; GA + log residual; GA + BCA
   residual; GA + birthweight surface) with in-sample, leave-one-year-out, and
   temporal out-of-sample weighted AUC, Brier score, and calibration deciles.
3. Cluster/block bootstrap confidence intervals on AUC differences; ratio-of-
   rate-ratios and zone x endpoint interaction for H2.
4. Cause-specific decomposition of growth-zone excess into ICD-10 cause groups.
5. Kitagawa decomposition of the Black--White gap (distribution vs within-zone).
6. Period-stratified (pre/pandemic/post) rate ratios, shift tests, and model
   transportability AUC.
7. Growth-standard adjudication by out-of-sample mortality discrimination.
8. Specification multiverse over W_REF, GA window, band width, minimum
   denominator, and fetal denominator definition.

## Reviewer-Proofing Defaults

- Describe BCA proxy parameters as public-data curve-fit quantities, not directly
  measured cell division.
- Treat race/ethnicity as social and clinical stratification, not genetic
  explanation.
- Do not claim clinical readiness; frame as external validation and method
  translation. The risk calculator is an educational demonstration only.
- Follow NCHS and CDC WONDER suppression rules in all tables and figures.

## Deviations Log

- The above-p90 percentage-of-excess shares are reported alongside rate ratios
  because the absolute above-p90 excess is small and percentage shares are
  unstable there; rate ratios are the primary above-p90 quantity.
- The customized-standard comparison uses empirical race-specific birthweight
  medians because the locally available NICHD tables are biometry-only and not
  directly birthweight-comparable.
- External cross-population validation is ecological (country-level) only;
  record-level external microdata require data-use agreements, so temporal
  extension (2007--2015 NCHS) is the planned generalizability route.
