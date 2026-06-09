# Analysis Plan

## Aim

Build a reproducible public-use NCHS aggregate-cell benchmark for comparing compact birthweight-for-gestational-age deviation metrics, including a BCA proxy residual, against fetal and birth-cohort linked infant mortality surfaces.

## Primary Inputs

- NCHS natality files for live-birth distributions.
- NCHS linked birth-infant death files for infant mortality outcomes.
- NCHS fetal death files for stillbirth/fetal-death outcomes.
- INTERGROWTH-21st, WHO, and NICHD fetal-growth standards.
- Cited BCA manuscripts/preprints for the proxy-equation structure and parameter definitions.

## Primary Cohort

- Singleton births or fetal deaths.
- Gestational age based on obstetric estimate where available.
- Exclude or sensitivity-test congenital anomalies and implausible gestational-age/weight combinations.

## Derived Metrics

- Conventional birthweight-for-gestational-age percentile and z-score.
- SGA and LGA indicators using 10th and 90th percentile cutoffs.
- BCA proxy expected weight by gestational age.
- BCA proxy residual and fitted curve parameters.
- Outcome-defined low-risk region in gestational-age/weight space.

## Core Outputs

- Reference-standard comparison figure: BCA proxy curve against INTERGROWTH, WHO, and NICHD centiles.
- U.S. birthweight-by-gestational-age density surface.
- Infant mortality risk surface by gestational age and birthweight.
- Fetal mortality risk surface by gestational age and delivery weight.
- Model comparison table for conventional percentile, log-residual, BCA proxy residual, and flexible birthweight-surface models.

## Reviewer-Proofing Defaults

- Describe BCA proxy parameters as public-data curve-fit quantities rather than directly measured cell division.
- Treat race/ethnicity as a social and clinical stratification variable.
- Do not claim clinical readiness; frame the first manuscript as external validation and method translation.
- Follow NCHS and CDC WONDER suppression rules in all tables and figures.
