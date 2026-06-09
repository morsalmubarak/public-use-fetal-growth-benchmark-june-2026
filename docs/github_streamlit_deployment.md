# GitHub And Streamlit Public Release Guide

Prepared: 2026-06-03

## Purpose

This guide describes how to publish the fetal-growth benchmark repository and
dashboard in a way that preserves auditability and avoids unsupported claims.
The repository should be published only after the final manuscript, supplement,
dashboard files, provenance files, and release manifest have been reviewed.

## Recommended Repository Name

`public-use-fetal-growth-benchmark`

## Files To Include In The Public Repository

Include:

- `README.md`
- `requirements.txt`
- `streamlit_app.py`
- `.streamlit/config.toml`
- `app_data/`
- `app_assets/`
- `docs/index.html`
- `manuscript/`
- `docs/provenance/`
- `scripts/`
- `src/`
- `CITATION.cff`

Exclude:

- raw NCHS ZIP files
- interrupted `.part` downloads
- Python cache files
- virtual environments
- private notes or unsupported draft claims

The raw public-use data files should be obtained from the documented public
source URLs in `docs/provenance/public_data_manifest.csv` and regenerated with
the repository scripts.

## GitHub Publication Steps

1. Create a public GitHub repository.
2. Upload the repository files listed above.
3. Confirm that `.gitignore` excludes raw large public-use files and cache
   files.
4. Make an initial commit with a factual message, for example:

```text
Initial public release of fetal-growth benchmark
```

5. Add a release tag after verifying the package:

```text
v2026.06.03
```

6. If a persistent citation is needed, archive the GitHub release on Zenodo or
   OSF and insert the resulting DOI/URL into the manuscript Data Availability
   statement.

## GitHub Pages Deployment

This package includes a static audit landing page:

```text
docs/index.html
```

Recommended settings:

- Source: deploy from a branch.
- Branch: the verified release branch.
- Folder: `/docs`.

After GitHub Pages is enabled, GitHub will provide a public URL. Use that URL as
the static audit-page link. The page does not run analyses; it summarizes
verified counts, interpretation boundaries, and links to manuscript/provenance
receipts.

## Streamlit Community Cloud Deployment

Recommended settings:

- Repository: the public GitHub repository.
- Branch: the verified release branch.
- Main file path: `streamlit_app.py`.
- Python environment: `requirements.txt`.

The dashboard reads generated summary files from `app_data/` and figures from
`app_assets/`. It does not load raw NCHS fixed-width files and does not generate
new manuscript results.

## Verification Before Public Release

Run:

```bash
python3 -m py_compile streamlit_app.py scripts/run_expanded_public_data_analysis.py
python3 scripts/run_public_release_audit.py
python3 scripts/check_public_data_package.py
python3 scripts/check_zip_integrity.py
python3 scripts/generate_release_manifest.py
```

For the dashboard:

```bash
streamlit run streamlit_app.py
```

## Integrity Requirements

Public statements should be limited to evidence documented in the repository.
The release should not claim an unsupported work timeline, private-data access,
biological validation of BCA, clinical superiority, or individual-level causal
inference unless such evidence is added and documented.
