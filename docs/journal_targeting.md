# Journal Targeting

Prioritized targets matched to the manuscript's strengths (reproducibility,
population-scale mechanism, and health equity). Listed with fit rationale and
format notes; confirm current scope and author instructions before submission.

## Tier 1 (high-impact general / specialty)

| Journal | Fit | Notes |
| --- | --- | --- |
| PLOS Medicine | Strong: public-data, reproducible, equity, methods transparency | Open data/code expected; STROBE/RECORD required (provided) |
| The Lancet Child & Adolescent Health | Strong: perinatal mortality, disparities, policy angle | Tight word limits; lead with cause + disparity findings |
| JAMA Pediatrics | Strong: national outcomes, clinical relevance | Emphasize cause-specific mechanism and risk calibration |
| BJOG / AJOG | Strong: fetal/infant growth, standards adjudication | Obstetric audience; foreground standards equivalence + above-p90 mechanism |

## Tier 2 (epidemiology / data-science methods)

| Journal | Fit | Notes |
| --- | --- | --- |
| International Journal of Epidemiology | Strong: decomposition methods, RECORD reporting | Methods-forward framing; multiverse appendix |
| American Journal of Epidemiology | Strong: Kitagawa decomposition, denominator rigor | Emphasize fetuses-at-risk and inference |
| Paediatric and Perinatal Epidemiology | Strong: perinatal denominators, standards | Good home if Tier 1 declines |

## Tier 3 (open / reproducibility-focused)

| Journal | Fit | Notes |
| --- | --- | --- |
| PLOS ONE | Broad: reproducibility, public data | Reliable open-access fallback |
| Scientific Reports | Broad: data-driven national analysis | Fast, broad readership |
| GigaScience | Strong: data + code artifact, Zenodo DOI | Good for the reproducible-pipeline angle |

## Framing By Audience

- **Clinical journals:** lead with the cause-specific mechanism (why above-p90
  fetal mortality is elevated) and the disparity decomposition's care implication.
- **Epidemiology/methods journals:** lead with the denominator framework, the
  Kitagawa decomposition, the tested endpoint asymmetry, and the specification
  multiverse.
- **Open/reproducibility venues:** lead with the end-to-end public-data pipeline,
  the automated claim verifier, and the Zenodo-archived release.

## Pre-Submission Checklist

- STROBE/RECORD checklist complete (`docs/strobe_record_checklist.md`).
- Pre-registration-style analysis plan (`docs/analysis_plan.md`).
- Cover letter (`docs/cover_letter.md`).
- Data/code availability statement with repository and Zenodo DOI (CITATION.cff).
- All manuscript numbers pass `scripts/verify_manuscript_claims.py`.
