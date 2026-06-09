# Release Package Assembly Protocol

Prepared: 2026-06-05

## Purpose

This document defines how the final manuscript, submission, GitHub/Streamlit,
and package-hash deliverables are assembled and verified. It is intended to make
the release process auditable without relying on private messages or informal
memory.

## Package Roles

| Package | Role | Intended use |
|---|---|---|
| `overleaf_bca_fetal_growth_final_20260603.zip` | Overleaf manuscript package | Upload to Overleaf or another LaTeX system for PDF compilation. |
| `bca_fetal_growth_submission_package_final_20260603.zip` | Full submission package | Manuscript, supplement, audit trail, scripts, dashboard assets, processed CSVs, and provenance files for reviewer sharing. |
| `bca_fetal_growth_submission_package.zip` | Generic-name copy of full submission package | Same current package under a filename retained for workflows expecting the generic name. |
| `github_public_release_20260603.zip` | Lightweight public GitHub/Streamlit package | Public repository upload and Streamlit/GitHub Pages deployment. |
| `final_package_hashes_20260604.csv` | External package hash receipt | SHA-256 and byte-size receipt for the final ZIP archives. |

## Inclusion Rules

Public release packages include:

- formal manuscript and supplement files;
- public dashboard script, dashboard CSVs, and dashboard figures;
- deterministic analysis and validation scripts;
- source manifests, release manifests, audit trail, and verification reports;
- GitHub Actions workflow for public-release validation;
- README, citation metadata, license, release notes, and publication checklist.

Public release packages exclude:

- raw NCHS ZIP files;
- interrupted `.part` downloads;
- local source PDFs;
- extracted codebook text dumps;
- internal project-guidance notes;
- Python bytecode and cache directories;
- private credentials, tokens, browser sessions, or account-specific secrets.

The full local workspace may contain raw public-use files under `data/raw` so
the analysis can be regenerated. Those files should not be committed to a
lightweight public repository or included in the Streamlit app package.

## Assembly Order

Use this order after final manuscript or script edits:

```bash
python3 scripts/generate_release_manifest.py
python3 scripts/run_public_release_audit.py
python3 scripts/generate_final_verification_report.py
```

Then update the release folders from the verified root files, regenerate
package-local manifests and reports, and run:

```bash
python3 scripts/run_public_release_audit.py
```

inside each release folder:

```text
deliverables/bca_fetal_growth_submission_package
deliverables/github_public_release_20260603
```

After rebuilding ZIP archives, refresh and verify the external package-hash
receipt:

```bash
python3 scripts/generate_final_verification_report.py
python3 scripts/verify_final_packages.py
```

## Required Verification Gates

Before sharing the final packages, all of the following must pass:

| Gate | Command or check |
|---|---|
| Root lightweight audit | `python3 scripts/run_public_release_audit.py` |
| Full submission package audit | `python3 scripts/run_public_release_audit.py` from `deliverables/bca_fetal_growth_submission_package` |
| GitHub/Streamlit package audit | `python3 scripts/run_public_release_audit.py` from `deliverables/github_public_release_20260603` |
| Required source-file availability | `python3 scripts/check_public_data_package.py` from the full local workspace |
| Raw ZIP readability | `python3 scripts/check_zip_integrity.py` from the full local workspace |
| Final ZIP hashes and member scan | `python3 scripts/verify_final_packages.py` |
| Archive integrity | `unzip -tq` for each final ZIP archive |
| Stale wording scan | Search final manuscript, docs, scripts, release folders, and final package receipts for forbidden overclaims and stale informal terms |

## Interpretation Boundaries

Passing this protocol means the release package is locally consistent,
hash-verifiable, and free of known forbidden public-release artifacts. It does
not prove that GitHub Pages, Streamlit, Zenodo, OSF, or another external site has
been deployed. Public URLs, commit SHAs, archive identifiers, and deployment
dates must be recorded separately after those external facts exist.

Use:

```text
docs/provenance/deployment_receipts_template.md
docs/provenance/author_contribution_evidence_template.md
```

for post-publication receipts and evidence-based author-contribution review.
