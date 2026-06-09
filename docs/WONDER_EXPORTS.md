# CDC WONDER Export Guide

CDC WONDER cannot be handled like a static file download. The user must accept the NCHS data-use restrictions in the browser, configure the query, and export the result as tab-delimited text or CSV. Save exports in `data/raw/cdc_wonder_exports/`.

Do not publish or display counts of 9 or fewer, or rates based on counts of 9 or fewer. Keep the exported query footer and notes with each file.

## Natality Expanded 2016-2024

Source: https://wonder.cdc.gov/natality-expanded-current.html

Primary pilot export:

- File: `data/raw/cdc_wonder_exports/natality_expanded_2016_2024_ga_bw_sex_singletons.txt`
- Years: 2016-2024.
- Group by: Year, Gestational Age Weekly, Birth Weight 100 gram increments, Sex of Child.
- Filter: Plurality or Multiple Birth = Single.
- Measure: Births.
- Export: tab-delimited text with labels and codes.

Covariate slice exports:

- Save in: `data/raw/cdc_wonder_exports/natality_expanded_2016_2024_covariate_slices/`
- Repeat the primary query but replace the fourth grouping variable with one covariate at a time:
  - Mother's Single Race or expanded race/Hispanic-origin field.
  - Mother's age group.
  - Live birth order.
  - Mother's tobacco use.
  - Pre-pregnancy diabetes.
  - Gestational diabetes.
  - Chronic hypertension.
  - Gestational hypertension or eclampsia.
  - Pre-pregnancy BMI, if available in the selected WONDER view.

Use larger birthweight or gestational-age bins if suppression creates sparse cells.

## Linked Birth/Infant Death Expanded 2017-2023

Documentation: https://wonder.cdc.gov/wonder/help/lbd-expanded.html

Primary pilot export:

- File: `data/raw/cdc_wonder_exports/linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons.txt`
- Years: 2017-2023.
- Group by: Year, Gestational Age at Birth, Birth Weight 100 gram increments if available, Sex.
- Filter: Plurality or Multiple Birth = Single.
- Measure: Infant deaths and linked live births/rate where available.
- Export: tab-delimited text with labels and codes.

Secondary outcome exports:

- Neonatal death: age at death under 28 days.
- Early neonatal death: age at death under 7 days.
- Cause-group exports only after the primary risk-surface analysis works.

## Fetal Deaths Expanded 2014-2024

Source: https://wonder.cdc.gov/fetal-deaths-expanded-current.html

Primary pilot export:

- File: `data/raw/cdc_wonder_exports/fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons.txt`
- Years: 2014-2024.
- Group by: Year, Gestational Age, Delivery Weight, Sex.
- Filter: Plurality = Single.
- Measure: Fetal deaths.
- Export: tab-delimited text with labels and codes.

Important denominator rule:

- Fetal mortality analyses require live births plus fetal deaths in the same gestational-age group. Use the NCHS fetal-death user guides and matched natality counts for denominator construction.

## Naming Rules

Use lowercase descriptive names with the dataset, years, and key groupings. Example:

```text
natality_expanded_2016_2024_ga_bw_sex_singletons.txt
linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons.txt
fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons.txt
```

