# Manuscript Files

Primary manuscript:

```bash
manuscript/main.tex
```

Supplement:

```bash
manuscript/supplement.tex
```

Complete audit trail:

```bash
docs/provenance/complete_analysis_audit_trail.md
docs/provenance/complete_analysis_audit_trail.tex
```

The LaTeX files include figures from `manuscript/figures/` and tables from
`manuscript/tables/`.

Regenerate all analysis outputs with:

```bash
python3 scripts/run_expanded_public_data_analysis.py
```

The current report is a record-level-derived public-use NCHS aggregate-cell
benchmark. The primary infant endpoint is birth-cohort linked infant mortality;
period-linked weighted infant mortality is retained as sensitivity. Fetal
results are delivery-based weight-band mortality surfaces, not prospective
fetuses-at-risk hazards.
