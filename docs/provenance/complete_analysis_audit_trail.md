# Complete Analysis Audit Trail

Project: BCA proxy-equation public-data fetal-growth analysis  
Primary manuscript: `manuscript/main.tex`  
Supplement: `manuscript/supplement.tex`  
Primary analysis script: `scripts/run_expanded_public_data_analysis.py`  
Prepared for audit/reproducibility review: 2026-05-27

## 1. Purpose Of This Document

This document explains, step by step, how the manuscript results were produced from public source files. It is meant to answer the practical audit questions:

- Where did the data come from?
- Which files were used?
- How were the 30 million-plus public birth records read?
- Which fixed-width fields were extracted?
- Which records were included or excluded?
- How were birthweight-for-gestational-age curves built?
- How were the log-cubic and BCA proxy expected-size models fit?
- How were birth-cohort infant-death, period-linked sensitivity, and fetal-death risk surfaces constructed?
- How were Tables 2-4 and the supplement tables/figures generated?
- How can another person rerun the analysis?

This is not a substitute for the code. It is a line-by-line audit companion for the code. The actual executable analysis is in:

```text
scripts/run_expanded_public_data_analysis.py
```

The deliverable package contains the same standalone script at:

```text
deliverables/bca_fetal_growth_submission_package/scripts/run_expanded_public_data_analysis.py
```

The script is self-contained for the expanded analysis. It does not depend on a hidden analysis module.

## 2. One-Command Regeneration

From the project root:

```bash
cd <project-root>
python3 scripts/run_expanded_public_data_analysis.py
```

That command:

1. Reads the public source files from `data/raw`.
2. Streams fixed-width records from NCHS ZIP files.
3. Extracts singleton live-birth, birth-cohort linked infant-death, period-linked infant-death sensitivity, and fetal-death records.
4. Builds processed Parquet and CSV analysis files in `data/processed`.
5. Builds sex-specific gestational-age mean birthweight curves.
6. Fits the log-cubic expected-size model.
7. Fits the BCA proxy expected-size model.
8. Builds birth-cohort infant, period-linked sensitivity, and fetal mortality surfaces.
9. Computes growth-zone mortality rate ratios and confidence intervals.
10. Runs model-comparison GLMs.
11. Reads WHO, INTERGROWTH, and NICHD public fetal-growth standards.
12. Generates manuscript and supplement tables.
13. Generates manuscript and supplement figures.
14. Rewrites `manuscript/main.tex` and `manuscript/supplement.tex`.
15. Writes the analysis summary and SHA-256 hash file.

Current script length after the cohort-linked upgrade:

```text
scripts/run_expanded_public_data_analysis.py: 3791 lines
deliverables/bca_fetal_growth_submission_package/scripts/run_expanded_public_data_analysis.py: 3791 lines after package rebuild
```

## 3. Software And Runtime Requirements

The project uses Python and common scientific/data packages. The main script imports and uses:

- `pandas`
- `numpy`
- `scipy`
- `statsmodels`
- `matplotlib`
- `seaborn`
- `openpyxl` through `pandas.read_excel`
- `pypdf` or equivalent PDF-reading support where available
- Python standard library modules including `zipfile`, `subprocess`, `hashlib`, `math`, `re`, `pathlib`, `collections`, and `dataclasses`

The script also uses system utilities indirectly for robust text extraction from archives and documents where needed:

- `unzip`
- `bsdtar` or ZIP-reading fallback logic for compressed fixed-width files

The project does not use private clinical data, restricted individual identifiers, simulated outcome data, or manually entered mortality counts.

## 4. Directory Layout Used By The Pipeline

The main script defines the project directories at the top of the file:

```python
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
FIGURES = ROOT / "outputs" / "expanded_figures"
TABLES = ROOT / "outputs" / "expanded_tables"
LATEX_TABLES = ROOT / "manuscript" / "expanded_tables"
MANUSCRIPT_FIGURES = ROOT / "manuscript" / "figures"
MANUSCRIPT_TABLES = ROOT / "manuscript" / "tables"
PROVENANCE = ROOT / "docs" / "provenance"
```

Meaning:

| Directory | Role |
|---|---|
| `data/raw` | Public source files exactly as downloaded or exported. |
| `data/processed` | Parsed record-level aggregates, model-ready CSVs, reference-standard tables. |
| `outputs/expanded_tables` | CSV versions of all expanded analysis tables. |
| `outputs/expanded_figures` | Generated PNG figures before mirroring into the manuscript folder. |
| `manuscript/tables` | LaTeX table files included by `main.tex` and `supplement.tex`. |
| `manuscript/figures` | Figure files included by `main.tex` and `supplement.tex`. |
| `docs/provenance` | Audit files, public data manifest, hash files, ZIP integrity results. |
| `deliverables/bca_fetal_growth_submission_package` | Clean package for sharing/submission. |

## 5. Public Source Data Used

### 5.1 NCHS Natality Public-Use Files

Location:

```text
data/raw/nchs_natality/us_data/
```

Files:

```text
Nat2016us.zip
Nat2017us.zip
Nat2018us.zip
Nat2019us.zip
Nat2020us.zip
Nat2021us.zip
Nat2022us.zip
Nat2023us.zip
Nat2024us.zip
```

User guides:

```text
data/raw/nchs_natality/user_guides/
```

Role:

- Primary live-birth denominator source.
- Used to construct national singleton birthweight-by-gestational-age distributions.
- Used to fit expected-size curves.
- Used to define sex- and gestational-age-specific p10, p50, and p90 thresholds.

Total parsed natality records reported by the pipeline:

```text
33,589,282
```

Analyzable singleton live births after core filters:

```text
32,448,118
```

### 5.2 NCHS Linked Birth-Infant Death Public-Use Files

Location:

```text
data/raw/nchs_linked_birth_infant_death/us_data/
```

Files:

```text
2017PE2016CO.zip
2018PE2017CO.zip
2019PE2018CO.zip
2020PE2019CO.zip
2021PE2020CO.zip
2022PE2021CO.zip
2023PE2022CO.zip
2024PE2023CO.zip
```

User guides:

```text
data/raw/nchs_linked_birth_infant_death/user_guides/
```

Role:

- Birth-cohort linked denominator records and two-year numerator files are used for the primary infant mortality endpoint.
- Period-linked denominator and weighted numerator records are retained as a sensitivity endpoint and concordance check.
- NCHS documentation states that birth-cohort files follow infants born in a given year and that record weights should not be applied when creating cohort files.

Total parsed period linked denominator records:

```text
29,633,197
```

Total parsed period linked infant-death numerator records:

```text
163,804
```

Weighted analyzable period linked infant deaths in the expanded source extraction:

```text
142,632
```

Primary user-created cohort linked extraction:

```text
cohort_denominator_records: 29,950,846
cohort_infant_death_records_after_cohort_filtering: 143,079
model_ready_cohort_denominator_births: 28,872,085
model_ready_cohort_infant_deaths: 143,077
```

The primary infant endpoint uses unweighted birth-cohort linked deaths. The decimal period-linked death counts remain only in the sensitivity endpoint because period-linked infant-death numerator files use record weights.

### 5.3 NCHS Fetal Death Public-Use Files

Location:

```text
data/raw/nchs_fetal_death/us_data/
```

Files:

```text
Fetal2014US_COD.zip
Fetal2015US_COD.zip
Fetal2016US_COD.zip
Fetal2017US_COD.zip
Fetal2018US_COD.zip
Fetal2019US_COD.zip
Fetal2020US_COD.zip
Fetal2021US_COD.zip
Fetal2022US_COD.zip
Fetal2023US_COD.zip
Fetal2024US_COD.zip
```

User guides:

```text
data/raw/nchs_fetal_death/user_guides/
```

Role:

- Fetal-death/stillbirth endpoint.
- Used to construct delivery-weight and gestational-age fetal mortality surfaces.
- Fetal death denominators are approximated as fetal deaths plus matched live births within harmonized cells.

Total parsed fetal-death records:

```text
498,185
```

Analyzable fetal deaths after broad extraction filters:

```text
222,075
```

Fetal deaths in the final model-ready joined analytic cell file:

```text
179,027
```

Important interpretation:

The fetal-death surface is a delivery-weight/gestational-age mortality surface. It is not a true prospective fetuses-at-risk hazard because public aggregate data do not observe all ongoing pregnancies at each gestational week.

### 5.4 CDC WONDER Aggregate Exports

Location:

```text
data/raw/cdc_wonder_exports/
```

Files include:

```text
natality_expanded_2016_2024_ga_bw_sex_singletons.txt
linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons.txt
fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons.txt
```

The folder also includes XML request files documenting the CDC WONDER query settings:

```text
api_requests/
api_xml/
```

Role:

- Stage-1 aggregate cross-checks.
- Reproducibility bridge to public web-query outputs.
- Not the main source for the final record-level tables.

### 5.5 WHO Fetal Growth Standards

Location:

```text
data/raw/who/
```

Main file:

```text
pmed.1002220.s007.xlsx
```

Role:

- External fetal-growth standard comparison.
- Used only as a reference-alignment check.
- Not used to define the U.S. empirical p10/p90 growth zones.

### 5.6 INTERGROWTH-21st Fetal Growth Standards

Location:

```text
data/raw/intergrowth/
```

Files include:

```text
efwhadlock-centiles-41ga.pdf
efwhadlock-zscores-41ga.pdf
estimated_fetal_weight_r_script_code.docx
intergrowth_hadlock_efw_calculator_1.xlsx
grow_fetal-ct_ac_table.pdf
grow_fetal-ct_bpd_table.pdf
grow_fetal-ct_fl_table.pdf
grow_fetal-ct_hc_table.pdf
grow_fetal-ct_ofd_table.pdf
grow_fetal-zs_ac_table.pdf
grow_fetal-zs_bpd_table.pdf
grow_fetal-zs_fl_table.pdf
grow_fetal-zs_hc_table.pdf
grow_fetal-zs_ofd_table.pdf
```

Role:

- External fetal biometry and estimated-fetal-weight comparator.
- Used for reference alignment, not as a clinical ranking against U.S. delivery birthweight.

### 5.7 NICHD Fetal Growth Study Materials

Location:

```text
data/raw/nichd/
```

Files:

```text
Estimated_Fetal_Weight_EFW_Calculator_0.pdf
FGCalculatorPercentileRange.pdf
```

Role:

- U.S.-based fetal-growth comparator.
- Parsed into long reference-standard tables where possible.

### 5.8 Michaelson, Grantz, And Project PDFs

Role:

- Conceptual framework and literature basis.
- Source documents for the BCA motivation.
- Not used as outcome data.

The source PDF inventory reports:

```text
source_pdf_count: 10
source_pdf_pages: 339
```

## 6. Raw ZIP Integrity Check

The archive integrity check was run with:

```bash
python3 scripts/check_zip_integrity.py
```

Output file:

```text
docs/provenance/zip_integrity_check.txt
```

Current result:

```text
SUMMARY ok=28 fail=0
```

The check covered:

- 11 fetal-death ZIP files.
- 8 linked birth-infant death ZIP files.
- 9 natality ZIP files.

## 7. Fixed-Width Field Extraction

### 7.1 Important Code Detail: Positions Are 1-Based

The helper function `bfield` converts the NCHS 1-based fixed-width field positions into Python byte slices:

```python
def bfield(line: bytes, start: int, end: int | None = None) -> bytes:
    if end is None:
        end = start
    return line[start - 1 : end].strip()
```

Therefore, a documented field position such as `sex` at position 475 is read with:

```python
bchar(line, 475)
```

### 7.2 Natality And Linked Birth Fields

The manuscript supplement field map reports:

| File family | Variable | Position | Role |
|---|---:|---:|---|
| Natality | `sex` | 475 | Sex-specific growth modeling. |
| Natality | `DPLURAL` | 454 | Singleton restriction. |
| Natality | `OEGest_Comb` | 499-500 | Gestational-age axis. |
| Natality | `DBWT` | 504-507 | Live-birth birthweight. |
| Linked denominator / linked numerator | `sex` | 475 | Sex-specific linked-birth modeling. |
| Linked denominator / linked numerator | `DPLURAL` | 454 | Singleton restriction. |
| Linked denominator / linked numerator | `OEGest_Comb` | 499-500 | Gestational-age axis. |
| Linked denominator / linked numerator | `BRTHWGT` | 512-515 | Linked-file birthweight. |
| Natality/linked birth covariates | `MRACEHISP` | 117 | Social/demographic stratification. |
| Natality/linked birth covariates | `CIG_REC` | 269 | Smoking stratification. |
| Natality/linked birth covariates | `BMI_R` | 287 | BMI stratification. |

Core natality parser:

```python
def parse_natality_record(line: bytes):
    sex = sex_label(bchar(line, 475))
    ga = bint(line, 499, 500, {99})
    weight = bint(line, 504, 507, {9999})
    plurality = bint(line, 454, 454, {9})
    return plurality, sex, ga, weight, weight_band_100(weight), natality_covariates(line)
```

Core linked-denominator parser:

```python
def parse_linked_birth_record(line: bytes):
    sex = sex_label(bchar(line, 475))
    ga = bint(line, 499, 500, {99})
    weight = bint(line, 512, 515, {9999})
    plurality = bint(line, 454, 454, {9})
    return plurality, sex, ga, weight, weight_band_100(weight), natality_covariates(line)
```

The linked birth file uses positions 512-515 for the linked-file birthweight field (`BRTHWGT`) used by this parser; natality birthweight uses `DBWT` at positions 504-507.

### 7.3 Linked Infant-Death Numerator Fields

The infant-death numerator parser reads the linked birth fields above and then extracts infant-death variables:

| Variable | Position | Role |
|---|---:|---|
| `AGEDX` | 1356-1358 | Age-at-death subgroup. |
| `UCODR130` | 1373-1375 | Infant cause-of-death subgroup. |
| `RECWT` | 1377-1384 | Period-linked numerator weighting; creates non-integer death counts. |

Parser:

```python
def parse_linked_record(line: bytes):
    plurality, sex, ga, weight, band, cov = parse_linked_birth_record(line)
    recwt = bfloat(line, 1377, 1384)
    if recwt is None:
        recwt = 1.0
    aged = bint(line, 1356, 1358, {999})
    cause = bfield(line, 1373, 1375).decode("ascii", errors="ignore") or "Unknown"
    return plurality, sex, ga, weight, band, cov, recwt, aged, cause
```

The weighted infant-death numerator is accumulated as:

```python
infant_core[(year, sex, ga, band)] += recwt
```

### 7.4 Fetal-Death Fields

The fetal-death parser reads:

| Variable | Position | Role |
|---|---:|---|
| `sex` | 316 | Sex-specific fetal-death surface. |
| `DPLURAL` | 301 | Singleton restriction. |
| `OEGest_Comb` | 340-341 | Gestational-age axis. |
| `DBWT` | 349-352 | Delivery-weight axis. |
| `IICOD` | 2603-2607 | Initiating cause of fetal death. |

Parser:

```python
def parse_fetal_record(line: bytes):
    sex = sex_label(bchar(line, 316))
    ga = bint(line, 340, 341, {99})
    weight = bint(line, 349, 352, {9999})
    plurality = bint(line, 301, 301, {9})
    cause = bfield(line, 2603, 2607).decode("ascii", errors="ignore") or "Unknown"
    return plurality, sex, ga, weight, weight_band_100(weight), fetal_covariates(line), cause
```

## 8. Inclusion And Exclusion Rules

### 8.1 Core Record-Level Filters

For natality:

```python
if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
    natality_core[(year, sex, ga, band)] += 1
```

For linked denominator births:

```python
if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
    linked_den_core[(year, sex, ga, band)] += 1
```

For linked infant-death numerators:

```python
if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
    infant_core[(year, sex, ga, band)] += recwt
```

For fetal deaths:

```python
if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
    fetal_core[(year, sex, ga, band)] += 1
```

Core filters:

- Singleton only.
- Sex must be Male or Female.
- Obstetric-estimate gestational age must be present.
- Birthweight or delivery weight must be valid.
- Weight must map to a 100 g band.

### 8.2 Weight Banding

All weights are grouped into 100 g bands:

```python
def weight_band_100(weight_g):
    if weight_g is None or weight_g <= 0:
        return None
    return int(weight_g // 100 * 100)
```

For analysis and plotting, each band is represented by its midpoint:

```python
weight_mid_g = weight_band_g + 50
```

Example:

- 3000 g band means 3000-3099 g.
- Midpoint used in modeling and figures is 3050 g.

## 9. Processing The 30 Million-Plus Records

### 9.1 Streaming Instead Of Loading Whole ZIPs

The pipeline streams lines from each ZIP archive instead of unzipping every file manually:

```python
for line in unzip_lines(zip_path, member):
    ...
```

This design matters because the natality files contain tens of millions of records. The script processes each record line-by-line, accumulates counts in `Counter` objects, then writes compact aggregated Parquet files.

### 9.2 Aggregation Keys

The core analysis key is:

```text
year, sex, ga_week, weight_band_g
```

Every record passing the filters is aggregated into this cell structure.

### 9.3 Core Aggregated Outputs

The parsed record-level sources are written to:

```text
data/processed/expanded_nchs_natality_core.parquet
data/processed/expanded_nchs_natality_covariates.parquet
data/processed/expanded_nchs_linked_denominator_core.parquet
data/processed/expanded_nchs_linked_infant_deaths_core.parquet
data/processed/expanded_nchs_linked_infant_deaths_covariates.parquet
data/processed/expanded_nchs_linked_infant_deaths_age.parquet
data/processed/expanded_nchs_linked_infant_deaths_causes.parquet
data/processed/expanded_nchs_cohort_denominator_core.parquet
data/processed/expanded_nchs_cohort_denominator_covariates.parquet
data/processed/expanded_nchs_cohort_infant_deaths_core.parquet
data/processed/expanded_nchs_cohort_infant_deaths_covariates.parquet
data/processed/expanded_nchs_cohort_infant_deaths_age.parquet
data/processed/expanded_nchs_cohort_infant_deaths_causes.parquet
data/processed/expanded_nchs_fetal_deaths_core.parquet
data/processed/expanded_nchs_fetal_deaths_covariates.parquet
data/processed/expanded_nchs_fetal_deaths_causes.parquet
data/processed/expanded_source_record_counts.parquet
```

These are intermediate audit files. They let a reviewer verify the pipeline without re-reading all fixed-width source archives every time.

### 9.4 Full Extraction Counts Versus Model-Ready Counts

The manuscript distinguishes three levels of counts:

1. Full parsed source counts.
2. Broad analyzable extraction counts.
3. Model-ready joined analytic-cell counts.

This distinction is essential. The final model-ready cell file is smaller than the full extraction because it is restricted to harmonized year/sex/gestational-age/weight cells needed for linked mortality analyses.

Model-ready file:

```text
data/processed/model_ready_ga_weight_sex_cells.csv
```

Current dimensions:

```text
19,166 rows
33 columns
```

Current model-ready totals:

```text
natality_births: 32,448,118
cohort_denominator_births / infant_denominator_births: 28,872,085
cohort_infant_deaths / infant_deaths: 143,077
period_infant_deaths_weighted: 142,620.416669
fetal_deaths: 179,027
fetal_denominator: 32,627,145
```

These totals intentionally separate birth-cohort infant, period-linked sensitivity, and fetal-period denominators. The primary infant mortality surface uses 2016-2023 birth-cohort linked denominator birth cells. The period-linked weighted surface is retained as sensitivity. The fetal mortality surface uses 2016-2024 natality live births plus 2016-2024 fetal deaths.

### 9.5 Count-Flow Table

The revised manuscript adds a count-flow table so that records, rows, weighted deaths, model-ready cells, and model-comparison cells are not mixed together.

Output:

```text
outputs/expanded_tables/expanded_table_count_flow.csv
manuscript/tables/table_count_flow.tex
```

Current count flow:

| Stage | Years | Unit | Rows/cells | Natality | Linked denom | Infant num | Fetal deaths | Fetal denom |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Raw source records | source-specific | records | 63,884,468 | 33,589,282 | 29,633,197 | 163,804 | 498,185 |  |
| Singleton valid natality rows | 2016-2024 | rows | 32,448,118 | 32,448,118 |  |  |  |  |
| Singleton valid linked denominator rows | 2017-2024 period files | rows | 28,644,762 |  | 28,644,762 |  |  |  |
| Singleton valid linked infant-death rows | 2017-2024 period files | rows / weighted deaths | 141,354 |  |  | 142,632.444976 |  |  |
| Singleton valid cohort denominator rows | 2016-2023 birth cohorts | rows | 28,872,085 |  | 28,872,085 |  |  |  |
| Singleton valid cohort infant-death rows | 2016-2023 birth cohorts | rows / unweighted deaths | 143,079 |  |  | 143,079 |  |  |
| Singleton valid fetal-death rows | 2014-2024 | rows | 222,075 |  |  |  | 222,075 |  |
| Harmonized infant model-ready cells | 2016-2023 birth cohorts | aggregate cells | 15,314 |  | 28,872,085 | 143,077 |  |  |
| Harmonized fetal model-ready cells | 2016-2024 | aggregate cells | 19,101 | 32,448,118 |  |  | 179,027 | 32,627,145 |
| Infant model-comparison cells | 2016-2023 cohorts, 24-42 weeks | aggregate cells | 6,111 |  | 28,750,979 | 99,253 |  |  |
| Fetal model-comparison cells | 2016-2024, 24-42 weeks | aggregate cells | 7,007 |  |  |  | 96,602 | 32,419,577 |

## 10. Denominator Concordance Check

The pipeline compares singleton natality births with linked denominator births for 2017-2024.

Output table:

```text
outputs/expanded_tables/expanded_table_denominator_concordance.csv
manuscript/tables/table_denominator_concordance.tex
```

Current concordance results:

| Year | Natality births | Linked denominator births | Difference | Relative difference percent |
|---:|---:|---:|---:|---:|
| 2017 | 3,727,649 | 3,728,351 | 702 | 0.0188 |
| 2018 | 3,669,736 | 3,670,407 | 671 | 0.0183 |
| 2019 | 3,628,705 | 3,629,448 | 743 | 0.0205 |
| 2020 | 3,499,833 | 3,500,729 | 896 | 0.0256 |
| 2021 | 3,547,665 | 3,549,554 | 1,889 | 0.0532 |
| 2022 | 3,553,730 | 3,555,454 | 1,724 | 0.0485 |
| 2023 | 3,487,259 | 3,488,996 | 1,737 | 0.0498 |
| 2024 | 3,519,989 | 3,521,823 | 1,834 | 0.0521 |

Purpose:

- Shows that the natality and linked-denominator parsing is internally consistent.
- Supports the validity of the fixed-width extraction.

## 11. Sex-Specific Birthweight-For-Gestational-Age Curves

### 11.1 Growth Summary Construction

Function:

```text
growth_summary()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 639-673
```

Inputs:

```text
data/processed/expanded_nchs_natality_core.parquet
```

Restrictions:

- Gestational age 17-47 weeks for the summary curve file.
- Positive live-birth counts.
- Singleton live births.
- Sex-specific groups.

For each sex and completed gestational week, the script computes:

- Total births.
- Weighted mean weight.
- Weighted standard deviation.
- Weighted p01, p03, p05, p10, p25, p50, p75, p90, p95, p97, and p99.

Weighted quantiles are computed using:

```python
cdf = np.cumsum(weights) - 0.5 * weights
cdf /= np.sum(weights)
return np.interp(quantiles, cdf, values)
```

The sex-specific mean file is written to:

```text
data/processed/sex_specific_ga_mean_birthweight.csv
```

Current dimensions:

```text
62 rows
16 columns
```

Rows:

- 31 female gestational-week rows.
- 31 male gestational-week rows.
- Gestational age range: 17-47 weeks.

Total births represented:

```text
32,448,118
```

### 11.2 Log-Cubic Expected-Size Model

Function:

```text
fit_growth_curves()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 674-746
```

Fit restriction:

- Gestational age 22-42 weeks.
- At least 100 births at the sex/gestational-week mean point.
- Separate model for Female and Male.

Model form:

```text
log(mean birthweight_g) = beta_0 + beta_1 * GA + beta_2 * GA^2 + beta_3 * GA^3
```

Code:

```python
x = fit["ga_week"].to_numpy(float)
y = np.log(fit["mean_weight_g"].to_numpy(float))
w = np.sqrt(fit["births"].to_numpy(float))
coeff = np.polyfit(x, y, deg=3, w=w)
yhat = np.polyval(coeff, x)
pred = np.exp(yhat)
```

Fit metrics:

- RMSE and MAPE are weighted by live births.
- log R2 is calculated on sex-specific gestational-week mean points.

### 11.3 BCA Proxy Expected-Size Model

The analysis implements a public-data proxy version of the BCA model.

Important caveat:

The state variable is not literal cell count. It is a dimensionless biomass proxy:

```text
N* = W / 3500 g
```

The reference weight is:

```python
BCA_WEIGHT_REF_G = 3500.0
```

Model equations implemented in the script:

```text
m = a^((N*)^b)
dN*/dt = (ln 2 / c) * N* * a^((N*)^b)
t(N*) = t0 + c/(b ln 2) * (Ei(eta * (N*)^b) - Ei(eta))
eta = -ln(a)
```

Here `a` is raised to the power `(N*)^b`; it is not multiplied by `(N*)^b`.

Core BCA functions:

| Function | Lines | Role |
|---|---:|---|
| `BCAParameters` | 66-78 | Stores fitted BCA proxy parameters. |
| `parameters_from_optimizer_vector()` | 81-89 | Converts optimizer vector into constrained parameters. |
| `mitotic_fraction()` | 91-94 | Computes `a^((N*)^b)`. |
| `growth_rate()` | 96-99 | Computes proxy growth rate. |
| `integrated_age_size()` | 101-108 | Computes integrated age-size equation. |
| `fit_bca_parameters()` | 119-163 | Fits BCA proxy parameters to sex-specific mean curves. |
| `invert_age_to_n()` | 165-184 | Numerically inverts age to biomass proxy. |
| `predict_bca_weight()` | 186-194 | Converts predicted `N*` back to grams. |

The BCA curve is fit to the same sex-specific mean points as the log-cubic curve.

The fitted BCA proxy parameters are public-data curve-fit quantities. They are not interpreted as direct cellular measurements.

### 11.4 Expected-Size Fit Results

Output table:

```text
outputs/expanded_tables/expanded_table_growth_model_fit.csv
manuscript/tables/table_growth_model_fit.tex
```

Current main fit results:

| Model | Sex | GA points | Births in fit | RMSE g | MAPE percent | log R2 |
|---|---|---:|---:|---:|---:|---:|
| Log-cubic baseline | Female | 21 | 15,834,450 | 12.090 | 0.338 | 0.999 |
| BCA proxy equation | Female | 21 | 15,834,450 | 13.748 | 0.422 | 0.997 |
| Log-cubic baseline | Male | 21 | 16,586,580 | 14.259 | 0.357 | 0.999 |
| BCA proxy equation | Male | 21 | 16,586,580 | 14.963 | 0.441 | 0.997 |

Interpretation:

- Both models closely approximate the national mean birthweight trajectory.
- The BCA proxy curve is competitive with the log-cubic baseline.
- This is not evidence that public birth records validate a cellular biological mechanism.

## 12. Residual Metrics

Function:

```text
add_growth_metrics()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 747-764
```

For every year/sex/gestational-age/weight-band cell:

```python
weight_mid_g = weight_band_g + 50
relative_residual = (weight_mid_g - expected_weight_g) / expected_weight_g
abs_relative_residual = abs(relative_residual)
bca_relative_residual = (weight_mid_g - bca_expected_weight_g) / bca_expected_weight_g
bca_abs_relative_residual = abs(bca_relative_residual)
```

Meaning:

- `relative_residual` is the log-cubic expected-size deviation.
- `bca_relative_residual` is the BCA proxy expected-size deviation.
- The absolute versions summarize distance from expected size regardless of direction.

## 13. Empirical Growth Zones

Growth zones are based on sex- and gestational-age-specific live-birth p10 and p90 thresholds:

```python
growth_zone = np.select(
    [weight_mid_g < p10_g, weight_mid_g > p90_g],
    ["Below empirical p10", "Above empirical p90"],
    default="Empirical p10-p90",
)
```

For fetal-death analyses, some fetal-death cells have no live births in the same year/sex/gestational-age/weight cell. The model-ready CSV therefore contains:

- `live_birth_growth_zone`
- `fetal_delivery_weight_zone`
- `growth_zone`

Fetal-death cells are assigned zones by comparing fetal delivery-weight band midpoint with sex- and gestational-age-specific live-birth p10 and p90 thresholds, even if that fetal cell has no same-cell live births.

## 14. Infant Mortality Surfaces

Function:

```text
build_risk_surfaces()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, build_risk_surfaces()
```

Primary birth-cohort linked infant surface construction:

```python
cohort_denominator = add_growth_metrics(
    frames["cohort_denominator_core"], curve, "cohort_denominator_births"
)
cohort_denominator["infant_denominator_births"] = (
    cohort_denominator["cohort_denominator_births"]
)
infant_surface = cohort_denominator[cohort_denominator["year"].between(2016, 2023)].merge(
    frames["cohort_infant_deaths_core"],
    on=["year", "sex", "ga_week", "weight_band_g"],
    how="left",
)
infant_surface["cohort_infant_deaths"] = infant_surface["cohort_infant_deaths"].fillna(0)
infant_surface["infant_deaths"] = infant_surface["cohort_infant_deaths"]
infant_surface["infant_mortality_per_1000"] = (
    infant_surface["infant_deaths"]
    / infant_surface["infant_denominator_births"] * 1000
)
```

Interpretation:

- Denominator: birth-cohort linked live births in the same cohort-year/sex/gestational-age/weight-band cell.
- Numerator: unweighted linked infant deaths among infants born in the cohort year.
- Output rate: infant deaths per 1,000 live births.
- Period-linked weighted infant mortality is built in parallel and retained as a sensitivity endpoint only.

Output:

```text
data/processed/expanded_infant_mortality_surface.parquet
```

## 15. Fetal Mortality Surface

Fetal surface construction:

```python
fetal_surface = natality[natality["year"].between(2016, 2024)].merge(
    fetal[fetal["year"].between(2016, 2024)],
    on=["year", "sex", "ga_week", "weight_band_g"],
    how="outer",
)
fetal_surface["denominator_births_plus_fetal_deaths"] = (
    fetal_surface["births"] + fetal_surface["fetal_deaths"]
)
fetal_surface["fetal_mortality_per_1000"] = (
    fetal_surface["fetal_deaths"] /
    fetal_surface["denominator_births_plus_fetal_deaths"] * 1000
)
```

Interpretation:

- Numerator: fetal deaths in a year/sex/gestational-age/delivery-weight cell.
- Denominator: live births plus fetal deaths in the matched cell.
- Output rate: fetal deaths per 1,000 births plus fetal deaths.

Key caveat:

This is a delivery-weight/gestational-age fetal mortality surface, not a true fetuses-at-risk hazard.

Output:

```text
data/processed/expanded_fetal_mortality_surface.parquet
```

## 16. Model-Ready CSV Files

Function:

```text
write_requested_processed_csvs()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 822-971
```

### 16.1 Sex-Specific Mean Birthweight CSV

Path:

```text
data/processed/sex_specific_ga_mean_birthweight.csv
```

Columns:

```text
sex
ga_week
births
mean_weight_g
sd_weight_g
p03_g
p05_g
p10_g
p50_g
p90_g
p95_g
p97_g
expected_weight_g
expected_minus_mean_g
bca_expected_weight_g
bca_expected_minus_mean_g
```

Current shape:

```text
62 rows x 16 columns
```

### 16.2 Model-Ready GA/Weight/Sex Cell CSV

Path:

```text
data/processed/model_ready_ga_weight_sex_cells.csv
```

Columns:

```text
year
sex
ga_week
weight_band_g
weight_mid_g
natality_births
linked_denominator_births
infant_denominator_births
infant_deaths_weighted
infant_mortality_per_1000
fetal_deaths
denominator_births_plus_fetal_deaths
fetal_mortality_per_1000
expected_weight_g
bca_expected_weight_g
cohort_denominator_births
cohort_infant_deaths
infant_deaths
period_infant_denominator_births
period_infant_deaths_weighted
period_infant_mortality_per_1000
relative_residual
abs_relative_residual
bca_relative_residual
bca_abs_relative_residual
growth_zone
live_birth_growth_zone
fetal_delivery_weight_zone
p10_g
p50_g
p90_g
in_growth_zone_summary_range
in_infant_model_comparison_range
in_fetal_model_comparison_range
in_model_comparison_range
```

Current shape:

```text
19,166 rows x 33 columns
```

Flags:

- `in_growth_zone_summary_range`: `ga_week` between 24 and 42.
- `in_infant_model_comparison_range`: `ga_week` between 24 and 42 and cohort-linked infant denominator at least 50.
- `in_fetal_model_comparison_range`: `ga_week` between 24 and 42 and fetal denominator at least 50.
- `in_model_comparison_range`: either endpoint-specific model-comparison flag is true.

## 17. Growth-Zone Mortality Rate Ratios

Function:

```text
summarize_zone_risk()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 972-1028
```

Restrictions:

- Gestational age 24-42 completed weeks.
- Denominator greater than 0.

Outcomes:

- Infant death.
- Fetal death.

Rate:

```text
rate_per_1000 = deaths / denominator * 1000
```

Reference group:

```text
Empirical p10-p90
```

Rate ratio:

```text
rate_ratio = rate_zone / rate_p10_p90
```

Confidence interval:

```text
SE(log RR) = sqrt(1/deaths_zone - 1/denom_zone + 1/deaths_ref - 1/denom_ref)
95% CI = exp(log(RR) +/- 1.96 * SE(log RR))
```

Output table:

```text
outputs/expanded_tables/expanded_table_growth_zone_rate_ratios.csv
manuscript/tables/table_growth_zone_rate_ratios.tex
```

Current primary results use the birth-cohort linked infant endpoint, not the period-linked weighted sensitivity endpoint:

| Outcome | Growth zone | Deaths | Denominator | Rate per 1,000 | RR vs p10-p90 | 95% CI |
|---|---|---:|---:|---:|---:|---|
| Cohort infant death | Above empirical p90 | 7,350 | 2,347,654 | 3.131 | 1.025 | 1.001-1.050 |
| Cohort infant death | Below empirical p10 | 23,821 | 2,263,899 | 10.522 | 3.445 | 3.395-3.495 |
| Cohort infant death | Empirical p10-p90 | 73,931 | 24,204,382 | 3.054 | 1.000 | 1.000-1.000 |
| Fetal death | Above empirical p90 | 8,581 | 2,641,083 | 3.249 | 1.315 | 1.285-1.344 |
| Fetal death | Below empirical p10 | 33,106 | 2,569,428 | 12.885 | 5.213 | 5.145-5.282 |
| Fetal death | Empirical p10-p90 | 67,449 | 27,289,296 | 2.472 | 1.000 | 1.000-1.000 |

Period-linked weighted infant mortality is retained as a sensitivity endpoint and is reported separately in `expanded_table_infant_endpoint_comparison.csv`:

| Endpoint | Growth zone | Deaths | Denominator | Rate per 1,000 | RR vs p10-p90 |
|---|---|---:|---:|---:|---:|
| Period-linked weighted sensitivity | Above empirical p90 | 7,308.6 | 2,319,335 | 3.151 | 1.026 |
| Period-linked weighted sensitivity | Below empirical p10 | 23,786.8 | 2,231,235 | 10.661 | 3.470 |
| Period-linked weighted sensitivity | Empirical p10-p90 | 73,849.4 | 24,038,854 | 3.072 | 1.000 |

Interpretation:

- Below-p10 cells have substantially higher cohort infant and fetal mortality than p10-p90 cells.
- Above-p90 cells show endpoint asymmetry: cohort infant mortality is only modestly elevated, while fetal mortality is more clearly elevated.
- Period-linked weighted sensitivity produces the same qualitative below-p10 conclusion but is not the primary infant endpoint.
- The confidence intervals are narrow because national denominators are very large; they should be read alongside effect size and limitations.

## 18. Infant Period-Linked Weight Sensitivity

Function:

```text
infant_period_weight_sensitivity()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 1029-1061
```

Issue:

Period-linked infant-death numerator records use weights. In sparse cells, weighted infant deaths can exceed same-cell linked denominator births.

Sensitivity:

1. Primary descriptive table: retains all cells.
2. Sensitivity: excludes cells where weighted infant deaths exceed same-cell linked denominator births.

Output:

```text
outputs/expanded_tables/expanded_table_infant_period_weight_sensitivity.csv
manuscript/tables/table_infant_period_weight_sensitivity.tex
```

Main sensitivity finding:

```text
Below-p10 infant-death RR changes from 3.470 to 3.446.
```

Interpretation:

The main below-p10 infant mortality association is not driven by the sparse weighted-cell inconsistency.

## 19. Residual-Bin Mortality Tables

Function:

```text
summarize_residual_bins()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 1062-1080
```

Residual bins:

```text
< -50%
-50 to -30%
-30 to -20%
-20 to -10%
-10 to +10%
+10 to +20%
+20 to +30%
+30 to +50%
> +50%
```

Restrictions:

- Gestational age 24-42 weeks.
- Positive denominator.

Output:

```text
outputs/expanded_tables/expanded_table_residual_bins.csv
manuscript/tables/table_residual_bins.tex
```

Purpose:

- Describes how mortality varies across compact residual bins.
- Demonstrates that extreme negative residuals have especially high mortality.
- Included in the supplement rather than the main manuscript.

## 20. Correlation Analysis

Functions:

```text
weighted_corr()
correlation_table()
```

Script locations:

```text
scripts/run_expanded_public_data_analysis.py, lines 1081-1123
```

Metrics compared with mortality rates:

- `relative_residual`
- `abs_relative_residual`
- `bca_relative_residual`
- `bca_abs_relative_residual`
- `weight_mid_g`

Correlations reported:

- Unweighted Pearson.
- Spearman.
- Weighted Pearson.

Weights:

- Infant: live-birth denominator.
- Fetal: births plus fetal deaths denominator.

Output:

```text
outputs/expanded_tables/expanded_table_correlation_summary.csv
manuscript/tables/table_correlation_summary.tex
```

Interpretation:

The supplement interprets these cautiously. Residual magnitude is positively associated with mortality in weighted aggregate-cell analyses, but correlation patterns vary by weighting and endpoint.

## 21. Model-Comparison GLMs

Functions:

```text
design_matrix()
model_comparison()
weighted_auc_from_cells()
```

Script locations:

```text
scripts/run_expanded_public_data_analysis.py, lines 1124-1263
```

Restrictions:

- Gestational age 24-42 completed weeks.
- Cell denominator at least 50.
- Events are finite and nonnegative.
- Events must not exceed denominator.
- Residual metrics must be finite.

Outcome model response:

```text
death_rate = deaths / denominator
```

Model family:

```python
sm.GLM(y, x, family=sm.families.Binomial(), var_weights=denominator)
```

Metrics:

- AIC.
- Brier score.
- Weighted AUC.
- Deviance pseudo-R2.

Pseudo-R2:

```text
1 - residual deviance / null deviance
```

Weighted AUC:

- Uses aggregate-cell denominators to reconstruct positive and negative event weights.
- Does not expand individual records.

### 21.1 Model Formulas

| Label | Formula content |
|---|---|
| `GA only` | Intercept + GA + GA^2. |
| `GA + p10/p90` | GA terms + sex + empirical growth-zone indicators. |
| `GA + log residual` | GA terms + sex + relative residual + absolute relative residual. |
| `GA + BCA residual` | GA terms + sex + BCA relative residual + BCA absolute relative residual. |
| `GA + BW surface` | GA terms + sex + weight in kg + weight in kg^2 + GA x weight. |

Code logic:

```python
out["const"] = 1.0
out["ga"] = df["ga_week"].astype(float)
out["ga2"] = out["ga"] ** 2

if model_name in {"percentile_zone", "residual", "bca_residual", "surface"}:
    out = pd.concat([out, pd.get_dummies(df["sex"], prefix="sex", drop_first=True, dtype=float)], axis=1)

if model_name == "percentile_zone":
    out = pd.concat([out, pd.get_dummies(df["growth_zone"], prefix="zone", drop_first=True, dtype=float)], axis=1)
elif model_name == "residual":
    out["relative_residual"] = df["relative_residual"].astype(float)
    out["abs_relative_residual"] = df["abs_relative_residual"].astype(float)
elif model_name == "bca_residual":
    out["bca_relative_residual"] = df["bca_relative_residual"].astype(float)
    out["bca_abs_relative_residual"] = df["bca_abs_relative_residual"].astype(float)
elif model_name == "surface":
    wkg = df["weight_mid_g"].astype(float) / 1000.0
    out["weight_kg"] = wkg
    out["weight_kg2"] = wkg**2
    out["ga_x_weight"] = out["ga"] * wkg
```

### 21.2 In-Sample Model-Comparison Results

Output:

```text
outputs/expanded_tables/expanded_table_model_comparison.csv
manuscript/tables/table_model_comparison.tex
```

Current results use the birth-cohort linked infant endpoint for infant models:

| Outcome | Model | Cells | Events | Denominator | AIC | Brier | Weighted AUC | Pseudo-R2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Cohort infant death | GA only | 6,111 | 99,253 | 28,750,979 | 959,671.6 | 0.000035 | 0.747 | 0.816 |
| Cohort infant death | GA + p10/p90 | 6,111 | 99,253 | 28,750,979 | 942,163.4 | 0.000023 | 0.772 | 0.897 |
| Cohort infant death | GA + log residual | 6,111 | 99,253 | 28,750,979 | 936,381.2 | 0.000026 | 0.780 | 0.924 |
| Cohort infant death | GA + BCA residual | 6,111 | 99,253 | 28,750,979 | 935,988.0 | 0.000026 | 0.780 | 0.926 |
| Cohort infant death | GA + BW surface | 6,111 | 99,253 | 28,750,979 | 931,911.0 | 0.000021 | 0.782 | 0.945 |
| Fetal death | GA only | 7,007 | 96,602 | 32,419,577 | 815,565.2 | 0.000091 | 0.868 | 0.854 |
| Fetal death | GA + p10/p90 | 7,007 | 96,602 | 32,419,577 | 792,927.0 | 0.000045 | 0.880 | 0.913 |
| Fetal death | GA + log residual | 7,007 | 96,602 | 32,419,577 | 780,655.7 | 0.000020 | 0.884 | 0.946 |
| Fetal death | GA + BCA residual | 7,007 | 96,602 | 32,419,577 | 780,570.6 | 0.000019 | 0.884 | 0.946 |
| Fetal death | GA + BW surface | 7,007 | 96,602 | 32,419,577 | 781,015.2 | 0.000041 | 0.887 | 0.945 |

Interpretation:

- Residual models improve over GA-only and p10/p90 zone models.
- BCA proxy residual models perform similarly to log-cubic residual models.
- The flexible birthweight surface remains a strong comparator.
- This is an in-sample benchmark. It supports the public-data utility of compact expected-size deviations, not a claim of clinical replacement or biological proof.

### 21.3 Temporal Out-Of-Sample Validation

The revised analysis adds temporal validation to avoid relying only on in-sample model benchmarking.

Design:

- Cohort infant models train on 2016-2020 and validate on 2021-2023.
- Fetal models train on 2016-2021 and validate on 2022-2024.
- The same GLM formulas and model-comparison restrictions are used.
- Validation reports Brier score, weighted AUC, and validation negative two log-likelihood rather than AIC.

Output:

```text
outputs/expanded_tables/expanded_table_temporal_validation.csv
manuscript/tables/table_temporal_validation.tex
```

Primary temporal validation:

| Outcome | Model | Train years | Validation years | Validation Brier | Validation AUC | Validation -2LL |
|---|---|---|---|---:|---:|---:|
| Cohort infant death | GA only | 2016-2020 | 2021-2023 | 0.000034 | 0.746 | 426,984.1 |
| Cohort infant death | GA + p10/p90 | 2016-2020 | 2021-2023 | 0.000021 | 0.769 | 420,644.3 |
| Cohort infant death | GA + log residual | 2016-2020 | 2021-2023 | 0.000027 | 0.777 | 418,700.8 |
| Cohort infant death | GA + BCA residual | 2016-2020 | 2021-2023 | 0.000027 | 0.777 | 418,569.9 |
| Cohort infant death | GA + BW surface | 2016-2020 | 2021-2023 | 0.000021 | 0.779 | 417,171.0 |
| Fetal death | GA only | 2016-2021 | 2022-2024 | 0.0000727 | 0.864 | 311,840.8 |
| Fetal death | GA + p10/p90 | 2016-2021 | 2022-2024 | 0.0000398 | 0.875 | 305,936.6 |
| Fetal death | GA + log residual | 2016-2021 | 2022-2024 | 0.0000243 | 0.879 | 302,707.0 |
| Fetal death | GA + BCA residual | 2016-2021 | 2022-2024 | 0.0000233 | 0.879 | 302,756.0 |
| Fetal death | GA + BW surface | 2016-2021 | 2022-2024 | 0.0000353 | 0.882 | 302,285.4 |

Supplemental train-period expected-curve sensitivity:

```text
outputs/expanded_tables/expanded_table_temporal_train_curve_sensitivity.csv
manuscript/tables/table_temporal_train_curve_sensitivity.tex
```

This sensitivity refits expected-size curves using training-period natality only before evaluating held-out later validation cells. Its results are very similar to the primary temporal validation table.

Additional temporal calibration output:

```text
outputs/expanded_tables/expanded_table_temporal_calibration_deciles.csv
manuscript/tables/table_temporal_calibration_deciles.tex
```

This table groups held-out validation cells into denominator-weighted predicted-risk deciles for the log-residual, BCA-residual, and birthweight-surface models. It reports observed events, expected events, denominator, observed rate, predicted rate, and observed/expected ratio. Primary infant models use cohort-linked denominators and unweighted cohort deaths.

Additional validation outputs:

```text
outputs/expanded_tables/expanded_table_leave_one_year_out_validation.csv
manuscript/tables/table_leave_one_year_out_validation.tex
outputs/expanded_tables/expanded_table_temporal_decision_curve.csv
manuscript/tables/table_temporal_decision_curve.tex
outputs/expanded_tables/expanded_table_infant_endpoint_comparison.csv
manuscript/tables/table_infant_endpoint_comparison.tex
```

These tables add leave-one-year-out validation, decision-curve style net-benefit summaries, and direct comparison of the birth-cohort linked primary infant endpoint with the period-linked weighted sensitivity endpoint.

Year fixed-effect sensitivity output:

```text
outputs/expanded_tables/expanded_table_year_fixed_effect_sensitivity.csv
manuscript/tables/table_year_fixed_effect_sensitivity.tex
```

This in-sample sensitivity adds calendar-year fixed effects to the same model families. It is not used for temporal validation because future validation years are not present as fitted categorical levels in the training period.

## 22. Covariate Descriptive Rates

Function:

```text
covariate_rates()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 1582-1639
```

Covariates:

- BMI group.
- Diabetes category.
- Hypertension category.
- Race/ethnicity category.
- Smoking.
- Prenatal care.
- Weight gain.
- Maternal age group.

Outputs:

```text
outputs/expanded_tables/expanded_table_covariate_rate_ratios.csv
outputs/expanded_tables/expanded_table_covariate_bmi.csv
outputs/expanded_tables/expanded_table_covariate_conditions.csv
outputs/expanded_tables/expanded_table_covariate_race_ethnicity.csv
```

Manuscript placement:

- Supplement only.

Interpretation:

- Descriptive feasibility results.
- Not adjusted causal estimates.
- Race/ethnicity is treated as a social/demographic stratification variable, not a genetic or biological explanation.

## 23. External Fetal-Growth Standards

Functions:

```text
parse_who_standards()
parse_intergrowth_biometry()
intergrowth_efw_standards()
parse_nichd_percentile_range()
extract_reference_standards()
standard_comparison_table()
biometry_standard_table()
```

Script locations:

```text
scripts/run_expanded_public_data_analysis.py, lines 1640-1839
```

Parsed outputs:

```text
data/processed/expanded_who_fetal_growth_long.parquet
data/processed/expanded_intergrowth_biometry_long.parquet
data/processed/expanded_intergrowth_efw_long.parquet
data/processed/expanded_nichd_percentile_range_long.parquet
```

External reference rows:

```text
28,257
```

Important interpretation:

The manuscript does not claim that delivery birthweight and ultrasound estimated fetal weight are interchangeable. WHO, INTERGROWTH, and NICHD standards are included to show that the framework can ingest and align public fetal-growth standards for comparison.

## 24. Table And Figure Generation

### 24.1 Table Generation

Core table functions:

```text
write_csv_and_latex()
write_covariate_subset_tables()
compact_table_display()
dataframe_to_wrapped_longtable()
dataframe_to_compact_table()
make_table_outputs()
```

Script locations:

```text
scripts/run_expanded_public_data_analysis.py, lines 2065-2575 and 2697-2824
```

Tables are written in two forms:

1. CSV audit tables:

```text
outputs/expanded_tables/*.csv
```

2. LaTeX manuscript tables:

```text
manuscript/tables/*.tex
```

The deliverable package copies the final LaTeX tables to:

```text
deliverables/bca_fetal_growth_submission_package/tables/
```

### 24.2 Figure Generation

Core figure function:

```text
plot_all()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 2576-2680
```

Figure mirroring function:

```text
mirror_clean_figure_names()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 2681-2696
```

Figures are first written to:

```text
outputs/expanded_figures/
```

Then mirrored to:

```text
manuscript/figures/
```

The deliverable package includes:

```text
figures/fig1_record_live_birth_density.png
figures/fig2_us_growth_vs_external_efw.png
figures/fig3_infant_mortality_surface_record_level.png
figures/fig4_fetal_mortality_surface_record_level.png
figures/fig5_growth_zone_rate_ratios.png
figures/fig6_covariate_rate_ratios.png
figures/fig7_external_standard_differences.png
```

### 24.3 Main Manuscript Figure Lineage

| Main figure | File | Source data | Purpose |
|---|---|---|---|
| Figure 1 | `fig1_record_live_birth_density.png` | `expanded_nchs_natality_core.parquet` with growth metrics | Live-birth density over GA/weight. |
| Figure 2 | `fig3_infant_mortality_surface_record_level.png` | `expanded_infant_mortality_surface.parquet` | Infant mortality surface. |
| Figure 3 | `fig4_fetal_mortality_surface_record_level.png` | `expanded_fetal_mortality_surface.parquet` | Fetal mortality surface. |
| Figure 4 | `fig5_growth_zone_rate_ratios.png` | `expanded_table_growth_zone_rate_ratios.csv` | Growth-zone mortality rate ratios. |

Note:

The manuscript figure numbering and the generated file numbering do not always match one-to-one because supplemental/reference figures are also generated. The LaTeX file controls the final manuscript order.

## 25. Manuscript And Supplement Generation

Function:

```text
write_expanded_latex()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 2839-3105
```

Outputs:

```text
manuscript/main.tex
manuscript/supplement.tex
```

The script writes the manuscript around the computed values in the analysis summary, generated tables, and generated figure names.

Key manuscript safeguards:

- The title frames the work as record-level public-data validation with a BCA proxy-equation comparison.
- The BCA state variable is described as a dimensionless biomass proxy.
- The paper does not claim to validate a cellular mechanism.
- The fetal-death denominator caveat is stated.
- Public-use data and IRB/data availability language are included.
- Model formulas and model-comparison restrictions are documented.

## 26. Provenance And Hashes

### 26.1 Summary File

Output:

```text
outputs/expanded_analysis_summary.md
```

Current summary:

```text
natality_records: 33,589,282
linked_denominator_records: 29,633,197
linked_death_records: 163,804
cohort_denominator_records: 29,950,846
cohort_death_records: 143,079
fetal_death_records: 498,185
singleton_births: 32,448,118
cohort_infant_deaths: 143,079
period_infant_deaths_weighted: 142,632
fetal_deaths: 222,075
model_ready_cells: 19,166
model_ready_natality_births: 32,448,118
model_ready_infant_denominator_births: 28,872,085
model_ready_infant_deaths: 143,077
model_ready_fetal_deaths: 179,027
model_ready_fetal_denominator: 32,627,145
external_reference_rows: 28,257
source_pdf_count: 10
source_pdf_pages: 339
inventory_rows: 14
```

### 26.2 SHA-256 Hash File

Function:

```text
write_clean_hashes()
```

Script location:

```text
scripts/run_expanded_public_data_analysis.py, lines 3117-3126
```

Output:

```text
docs/provenance/expanded_analysis_hashes_sha256.txt
```

Current hashed files:

```text
data/processed/expanded_nchs_natality_core.parquet
data/processed/expanded_nchs_linked_infant_deaths_core.parquet
data/processed/expanded_nchs_fetal_deaths_core.parquet
scripts/run_expanded_public_data_analysis.py
manuscript/main.tex
manuscript/supplement.tex
```

Current hashes:

```text
5ccad901dc4b531ba041a73d27e8df7099d84bd031415c3bc9e014b43baf54aa  data/processed/expanded_nchs_natality_core.parquet
f9762a137db87c2d4b596a5608a38e1d1316379397b9abf32359b12588c95735  data/processed/expanded_nchs_linked_infant_deaths_core.parquet
54f8cd1484836210ba05d90a8b4991cf8a3f27cdd6cd4e492978ed8459ed5af6  data/processed/expanded_nchs_fetal_deaths_core.parquet
c4c5225d95be673022516b9394748ab1bcee641d4d7b0ba22999d67899fc1bb8  scripts/run_expanded_public_data_analysis.py
ed3587307afff3da52a6d77a02ac5af4bff072d9591d5654b8b1ea36770708d0  manuscript/main.tex
15dab345bb0804d11f378379bce64e0cd712701826a0067099b292193fa70340  manuscript/supplement.tex
```

## 27. Full Pipeline Order

The `main()` function executes in this exact order:

```python
frames = parse_record_level_sources(force=False)
refs = extract_reference_standards()
pdfs = source_pdf_inventory()
wonder = wonder_exports_inventory()

growth = growth_summary(frames["natality_core"])
growth_curve, fit = fit_growth_curves(growth)
surfaces = build_risk_surfaces(frames, growth_curve)
model_ready_cells = write_requested_processed_csvs(growth_curve, surfaces)
zone_risk = summarize_zone_risk(surfaces["infant_surface"], surfaces["fetal_surface"])
infant_sensitivity = infant_period_weight_sensitivity(surfaces["infant_surface"])
residual_bins = summarize_residual_bins(surfaces["infant_surface"], surfaces["fetal_surface"])
correlations = correlation_table(surfaces["infant_surface"], surfaces["fetal_surface"])
models = model_comparison(surfaces["infant_surface"], surfaces["fetal_surface"])
year_sensitivity = year_fixed_effect_sensitivity(surfaces["infant_surface"], surfaces["fetal_surface"])
temporal_models = temporal_validation(surfaces["infant_surface"], surfaces["fetal_surface"])
temporal_calibration = temporal_calibration_table(surfaces["infant_surface"], surfaces["fetal_surface"])
temporal_curve_sensitivity = temporal_train_curve_sensitivity(frames)
cov_rates = covariate_rates(frames)
standard_comp = standard_comparison_table(growth_curve, refs)

growth.to_csv(...)
growth_curve.to_csv(...)
growth.to_parquet(...)
growth_curve.to_parquet(...)
cov_rates.to_parquet(...)

inventory = make_table_outputs(...)
plot_all(...)
mirror_clean_figure_names()

summary = {...}
write_summary(summary)
write_expanded_latex(summary)
write_clean_hashes(...)
```

This is the code-level skeleton of the whole analysis.

## 28. Function Map With Line Numbers

This is the audit map for the main analysis script:

| Lines | Function/block | Role |
|---:|---|---|
| 31-39 | Directory constants | Defines project paths. |
| 61-194 | BCA helper functions | Implements BCA proxy equations and prediction. |
| 203-243 | ZIP/text helper functions | Reads archive members. |
| 245-277 | Fixed-width helpers | Extracts byte fields and converts values. |
| 279-377 | Labeling helpers | Weight bands, sex, race/ethnicity, BMI, diabetes, hypertension. |
| 379-405 | Covariate parsers | Natality and fetal covariate extraction. |
| 414-448 | Record parsers | Natality, linked birth, linked death, fetal death parsing. |
| 449-624 | `parse_record_level_sources()` | Streams public ZIPs and builds processed Parquet files. |
| 625-638 | `weighted_quantile()` | Computes weighted empirical quantiles. |
| 639-673 | `growth_summary()` | Builds sex/GA birthweight summaries. |
| 674-746 | `fit_growth_curves()` | Fits log-cubic and BCA expected-size models. |
| 747-764 | `add_growth_metrics()` | Adds expected weights, residuals, and growth zones. |
| 765-821 | `build_risk_surfaces()` | Builds linked-denominator infant and natality-plus-fetal fetal mortality surfaces. |
| 822-971 | `write_requested_processed_csvs()` | Writes model-ready CSVs with explicit natality, linked denominator, infant, and fetal denominator columns. |
| 972-1028 | `summarize_zone_risk()` | Computes Table 3 rates, RRs, CIs. |
| 1029-1061 | `infant_period_weight_sensitivity()` | Tests weighted-death inconsistency sensitivity using linked denominator births. |
| 1062-1123 | Residual-bin and correlation functions | Builds residual-bin rates and correlation summaries. |
| 1124-1305 | Model-comparison functions | Fits in-sample GLMs, weighted AUC, year fixed-effect sensitivity, and pseudo-likelihood metrics. |
| 1316-1581 | Temporal validation/calibration functions | Trains on earlier years, validates on 2022-2024, reports calibration deciles, and includes train-period expected-curve sensitivity. |
| 1582-1639 | `covariate_rates()` | Builds descriptive covariate mortality tables. |
| 1640-1839 | External-standard parsers | Reads WHO, INTERGROWTH, NICHD standards. |
| 1843-2064 | Inventory, concordance, count-flow, checklist functions | Source inventory, denominator check, count-flow table, and RECORD/STROBE-style checklist. |
| 2065-2575 | Table formatting functions | Writes CSV and LaTeX tables. |
| 2576-2696 | Figure functions | Generates and mirrors plots. |
| 2697-2824 | `make_table_outputs()` | Writes all table outputs. |
| 2839-3105 | `write_expanded_latex()` | Writes main manuscript and supplement. |
| 3106-3126 | Summary/hash functions | Writes summary and SHA-256 hashes. |
| 3127-3225 | `main()` | Orchestrates the full pipeline. |

## 29. Table Lineage

| Manuscript/supplement table | CSV source | Generating function |
|---|---|---|
| Data inventory | `expanded_table_data_inventory.csv` | `source_data_inventory()` / `make_table_outputs()` |
| Count flow | `expanded_table_count_flow.csv` | `count_flow_table()` |
| Denominator concordance | `expanded_table_denominator_concordance.csv` | `denominator_concordance()` |
| Growth model fit | `expanded_table_growth_model_fit.csv` | `fit_growth_curves()` |
| Growth-zone rate ratios | `expanded_table_growth_zone_rate_ratios.csv` | `summarize_zone_risk()` |
| Model comparison | `expanded_table_model_comparison.csv` | `model_comparison()` |
| Year fixed-effect sensitivity | `expanded_table_year_fixed_effect_sensitivity.csv` | `year_fixed_effect_sensitivity()` |
| Temporal validation | `expanded_table_temporal_validation.csv` | `temporal_validation()` |
| Temporal calibration deciles | `expanded_table_temporal_calibration_deciles.csv` | `temporal_calibration_table()` |
| Temporal train-curve sensitivity | `expanded_table_temporal_train_curve_sensitivity.csv` | `temporal_train_curve_sensitivity()` |
| RECORD/STROBE-style checklist | `expanded_table_reporting_checklist.csv` | `reporting_checklist_table()` |
| Fixed-width field map | `expanded_table_fixed_width_field_map.csv` | `make_table_outputs()` |
| BCA proxy parameters | `expanded_table_bca_proxy_parameters.csv` | `fit_growth_curves()` / `make_table_outputs()` |
| Infant sensitivity | `expanded_table_infant_period_weight_sensitivity.csv` | `infant_period_weight_sensitivity()` |
| Residual bins | `expanded_table_residual_bins.csv` | `summarize_residual_bins()` |
| Correlations | `expanded_table_correlation_summary.csv` | `correlation_table()` |
| Covariate tables | `expanded_table_covariate_*.csv` | `covariate_rates()` |
| External EFW comparison | `expanded_table_external_efw_comparison.csv` | `standard_comparison_table()` |
| Biometry standards | `expanded_table_biometry_standards.csv` | `biometry_standard_table()` |
| Infant causes | `expanded_table_infant_cause_recodes.csv` | `parse_record_level_sources()` |
| Fetal causes | `expanded_table_fetal_initiating_causes.csv` | `parse_record_level_sources()` |
| Source PDF inventory | `expanded_table_source_pdf_inventory.csv` | `source_pdf_inventory()` |
| CDC WONDER inventory | `expanded_table_wonder_export_inventory.csv` | `wonder_exports_inventory()` |

## 30. Figure Lineage

| Figure file | Data source | Generating function |
|---|---|---|
| `fig1_record_live_birth_density.png` | Natality cells with growth metrics | `plot_all()` |
| `fig2_us_growth_vs_external_efw.png` | U.S. mean curves + external EFW standards | `plot_all()` |
| `fig3_infant_mortality_surface_record_level.png` | Infant mortality surface | `plot_all()` |
| `fig4_fetal_mortality_surface_record_level.png` | Fetal mortality surface | `plot_all()` |
| `fig5_growth_zone_rate_ratios.png` | Growth-zone RR table | `plot_all()` |
| `fig6_covariate_rate_ratios.png` | Covariate rate-ratio table | `plot_all()` |
| `fig7_external_standard_differences.png` | External reference comparison table | `plot_all()` |

## 31. What Was Not Done

The manuscript deliberately does not claim the following:

- It does not claim public birth records prove cellular mitotic biology.
- It does not claim the BCA proxy parameters are literal cellular measurements.
- It does not claim birthweight at delivery is the same as longitudinal fetal growth velocity.
- It does not claim WHO, INTERGROWTH, NICHD, and delivery birthweight are clinically interchangeable.
- It does not claim fetal-death rates are true prospective fetuses-at-risk hazards.
- It does not claim covariate rate ratios are adjusted causal effects.
- It does not claim the metric is ready to replace clinical fetal-growth standards.
- It does not claim the BCA proxy establishes cellular mechanism or clinically replaces conventional alternatives.

The defensible claim is:

```text
Record-level-derived U.S. public vital-statistics aggregate cells can be
reproducibly assembled into fetal and birth-cohort linked infant mortality surfaces.
Compact deviations from expected birthweight-for-gestational-age, including a
BCA proxy residual, are computable and outcome-associated, but not
shown to establish cellular mechanism or clinical replacement.
```

## 32. Clean Submission Package

The clean deliverable package is:

```text
deliverables/bca_fetal_growth_submission_package/
```

Zip file:

```text
deliverables/bca_fetal_growth_submission_package.zip
```

Package contents include:

```text
main.tex
supplement.tex
references.bib
tables/
figures/
data/processed/model_ready_ga_weight_sex_cells.csv
data/processed/sex_specific_ga_mean_birthweight.csv
scripts/run_expanded_public_data_analysis.py
scripts/run_wonder_analysis.py
scripts/check_public_data_package.py
scripts/check_zip_integrity.py
provenance/expanded_analysis_summary.md
provenance/expanded_data_authenticity_audit.md
provenance/expanded_analysis_hashes_sha256.txt
provenance/public_data_manifest.csv
provenance/zip_integrity_check.txt
```

The package README states:

```text
Primary reproducibility command:
  python3 scripts/run_expanded_public_data_analysis.py
```

## 33. Package Validation Commands

From the project root:

```bash
python3 scripts/check_zip_integrity.py
python3 scripts/run_expanded_public_data_analysis.py
python3 scripts/check_public_data_package.py
unzip -tq deliverables/bca_fetal_growth_submission_package.zip
```

The ZIP integrity check of raw NCHS archives currently reports:

```text
SUMMARY ok=28 fail=0
```

The deliverable ZIP test previously passed with:

```text
unzip -tq deliverables/bca_fetal_growth_submission_package.zip
```

## 34. If Asked "How Did You Get The Results?"

The short audit answer is:

1. Public NCHS natality, linked birth-infant death, and fetal-death fixed-width ZIP files were downloaded into `data/raw`.
2. The script streamed each ZIP line-by-line and extracted only documented public-use fields.
3. Records were restricted to singleton births/deaths with valid sex, obstetric-estimate gestational age, and birthweight/delivery weight.
4. Records were aggregated into year/sex/gestational-age/100 g weight-band cells.
5. Natality cells created sex-specific birthweight-for-gestational-age distributions and p10/p50/p90 thresholds.
6. A log-cubic expected-size curve and a BCA proxy expected-size curve were fit to national sex-specific mean birthweight trajectories.
7. Each cell received expected weights, residuals, absolute residuals, and empirical p10/p90 growth-zone labels.
8. Birth-cohort infant-death numerator cells were joined to cohort denominator cells for the primary infant endpoint; period-linked weighted cells were retained separately as sensitivity.
9. Fetal-death cells were joined to live-birth cells to compute delivery-based weight/gestational-age fetal death rates.
10. Rate ratios, confidence intervals, residual-bin summaries, correlations, in-sample GLMs, and temporal validation GLMs were computed from those analytic cells.
11. WHO, INTERGROWTH, and NICHD standards were parsed only for external reference alignment.
12. Tables, figures, the manuscript, the supplement, provenance summaries, and SHA-256 hashes were generated by the same script.

## 35. Files To Show An Auditor First

If someone asks to audit the project, show these files first:

```text
scripts/run_expanded_public_data_analysis.py
data/processed/model_ready_ga_weight_sex_cells.csv
data/processed/sex_specific_ga_mean_birthweight.csv
outputs/expanded_analysis_summary.md
outputs/expanded_tables/expanded_table_growth_model_fit.csv
outputs/expanded_tables/expanded_table_growth_zone_rate_ratios.csv
outputs/expanded_tables/expanded_table_model_comparison.csv
outputs/expanded_tables/expanded_table_temporal_validation.csv
outputs/expanded_tables/expanded_table_count_flow.csv
docs/provenance/expanded_analysis_hashes_sha256.txt
docs/provenance/zip_integrity_check.txt
docs/provenance/public_data_manifest.csv
manuscript/main.tex
manuscript/supplement.tex
```

In the clean package, the corresponding files are:

```text
deliverables/bca_fetal_growth_submission_package/scripts/run_expanded_public_data_analysis.py
deliverables/bca_fetal_growth_submission_package/data/processed/model_ready_ga_weight_sex_cells.csv
deliverables/bca_fetal_growth_submission_package/data/processed/sex_specific_ga_mean_birthweight.csv
deliverables/bca_fetal_growth_submission_package/provenance/expanded_analysis_summary.md
deliverables/bca_fetal_growth_submission_package/provenance/expanded_analysis_hashes_sha256.txt
deliverables/bca_fetal_growth_submission_package/provenance/zip_integrity_check.txt
deliverables/bca_fetal_growth_submission_package/provenance/public_data_manifest.csv
deliverables/bca_fetal_growth_submission_package/main.tex
deliverables/bca_fetal_growth_submission_package/supplement.tex
```

## 36. Final Audit Position

The results are traceable from public raw data to processed analytic cells to tables and figures.

The main analysis is reproducible through:

```text
scripts/run_expanded_public_data_analysis.py
```

The processed data and manuscript tables support the manuscript's central claim:

```text
Compact expected-size deviations, including the BCA proxy residual,
are computable from public vital-statistics cells and are associated with fetal
and infant mortality risk.
```

The analysis remains appropriately framed as a public-data validation and BCA proxy-equation comparison, not a biological proof of the BCA mechanism.
