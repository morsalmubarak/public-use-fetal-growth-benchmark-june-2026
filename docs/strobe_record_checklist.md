# STROBE / RECORD Reporting Checklist

This checklist maps the manuscript to the STROBE (observational studies) and
RECORD (routinely collected health data) reporting guidelines. Section/line
references point to `manuscript/main.tex` and `manuscript/supplement.tex`.

| Item | Guideline | Addressed | Where |
| --- | --- | --- | --- |
| 1a | Title/abstract: design in title or abstract | Yes | Title; Abstract |
| 1b | Abstract: informative balanced summary | Yes | Abstract |
| RECORD 1.1 | Databases/populations described | Yes | Data; Methods |
| RECORD 1.2 | Population selection from source codes | Yes | Methods (singleton, GA, weight filters) |
| RECORD 1.3 | Data cleaning / linkage described | Yes | Methods; supplement field map |
| 2 | Background/rationale | Yes | Introduction |
| 3 | Objectives / hypotheses | Yes | Introduction; `docs/analysis_plan.md` |
| 4 | Study design | Yes | Methods (aggregate-cell national benchmark) |
| 5 | Setting, periods | Yes | Methods (2016--2024; 2007--2015 extension plan) |
| 6 | Participants / cells; eligibility | Yes | Methods |
| RECORD 6.1 | Selection of records / validation | Yes | Methods; supplement count flow |
| RECORD 6.2 | Linkage method | Yes | Methods (cohort denominator + 2-year numerator) |
| 7 | Variables: outcomes, exposures, covariates | Yes | Methods |
| RECORD 7.1 | Classification codes listed | Yes | Methods; supplement cause tables; codebooks |
| 8 | Data sources / measurement | Yes | Data; Methods |
| 9 | Bias | Yes | Methods; Limitations |
| 10 | Study size | Yes | Results (record counts); count-flow table |
| 11 | Quantitative handling of variables | Yes | Methods (cells, residuals, zones) |
| 12 | Statistical methods, validation, multiverse | Yes | Methods; Robustness subsection |
| RECORD 12.1 | Data access/cleaning for analysis | Yes | Methods; supplement reproducibility |
| RECORD 12.2 | Linkage QC | Yes | Denominator-concordance table |
| 13 | Descriptive data | Yes | Results; supplement covariate tables |
| 14 | Outcome events | Yes | Results; surfaces |
| 15 | Main results with precision (CI) | Yes | Results (rate ratios, AUC, decompositions) |
| 16 | Other analyses / subgroups / sensitivity | Yes | Cause, disparity, COVID, standards, multiverse |
| 17 | Key results vs objectives | Yes | Discussion |
| 18 | Limitations | Yes | Limitations |
| 19 | Interpretation | Yes | Discussion |
| 20 | Generalizability | Yes | Discussion; external/temporal validation plans |
| 21 | Funding | Yes | Ethics, Funding, Conflicts subsection |
| RECORD 22.1 | Access to protocol / data / code | Yes | Repository; supplement; provenance manifest |

## Notes

- No external funding; no conflicts of interest.
- All data are public-use, de-identified vital statistics; no IRB required.
- Code, processed CSVs, SHA-256 manifests, and regeneration commands are in the
  public repository and provenance directory.
