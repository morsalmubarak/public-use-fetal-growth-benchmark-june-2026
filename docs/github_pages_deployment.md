# GitHub Pages Audit Landing Page

Prepared: 2026-06-04

## Purpose

This repository includes a static GitHub Pages landing page at:

```text
docs/index.html
```

The page is intended as a public audit entry point for reviewers who want a
short source-to-result overview before opening the manuscript, supplement,
audit trail, or Streamlit dashboard. It does not generate new analyses and does
not replace the manuscript or supplement.

The `/docs` tree also includes a small manuscript mirror:

```text
docs/manuscript/main.tex
docs/manuscript/supplement.tex
docs/manuscript/references.bib
```

These mirrored files allow the static Pages site to link to the manuscript
source without relying on paths outside the published `/docs` folder.

## Recommended GitHub Pages Settings

After the repository is published:

1. Open the repository settings.
2. Select **Pages**.
3. Choose **Deploy from a branch**.
4. Choose the verified release branch.
5. Choose the `/docs` folder.
6. Save the settings.

GitHub will provide a public URL for the static page after deployment.

## Relationship To Streamlit

The GitHub Pages page and Streamlit dashboard serve different purposes:

- GitHub Pages: static, concise audit landing page with headline counts,
  interpretation boundaries, and links to receipts.
- Streamlit: interactive dashboard for generated summary tables and figures in
  `app_data/` and `app_assets/`.

Both surfaces should be linked from the repository README after deployment.

## Required Integrity Boundaries

The page should not claim:

- individual-level causality;
- biological validation of the Binary Cellular Analysis proxy;
- replacement of existing clinical growth standards;
- unsupported work-history timelines;
- access to private clinical records or hidden geography.

All public statements should remain traceable to the manuscript tables,
provenance files, source manifests, or deterministic scripts in the repository.
