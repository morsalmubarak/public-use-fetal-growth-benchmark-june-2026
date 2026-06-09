# Deployment Guide (GitHub + Streamlit)

Follow these steps once on a machine with GitHub access. Estimated time: 15–20 minutes.

## 1. Pre-flight checks

```bash
cd "/Users/sadiqmubarak/Desktop/Michealson Project"
make all-checks
bash scripts/publish_to_github.sh
```

## 2. Create GitHub repository

1. Open https://github.com/new
2. Repository name: `public-use-fetal-growth-benchmark`
3. Visibility: **Public**
4. Do **not** initialize with README (this project already has one)
5. Create repository

## 3. Push code

```bash
git remote add origin https://github.com/sadiqmubarak2008-lang/public-use-fetal-growth-benchmark.git
git push -u origin main
```

## 4. Enable GitHub Pages

**Option A — GitHub Actions (recommended)**

1. Repository → Settings → Pages
2. Source: **GitHub Actions**
3. The workflow `.github/workflows/deploy-pages.yml` deploys `/docs` on every push to `main`

**Option B — Branch deploy**

1. Settings → Pages → Deploy from branch
2. Branch: `main`, folder: `/docs`

Expected URL: `https://sadiqmubarak2008-lang.github.io/public-use-fetal-growth-benchmark/`

## 5. Deploy Streamlit Community Cloud

1. Sign in at https://share.streamlit.io with GitHub
2. **New app** → select `sadiqmubarak2008-lang/public-use-fetal-growth-benchmark`
3. Branch: `main`, main file: `streamlit_app.py`
4. Advanced settings: Python 3.11, requirements from `requirements.txt`
5. Deploy

Expected URL pattern: `https://public-use-fetal-growth-benchmark.streamlit.app/`

## 6. Record deployment receipts

Copy actual URLs and commit SHA into:

```text
docs/provenance/deployment_receipts_template.md
```

Update `docs/public_urls.json` if URLs differ from defaults.

## 7. Optional: Zenodo archive

1. Link Zenodo to GitHub repository
2. Create a release tag `v2026.06.09`
3. Add Zenodo DOI to `CITATION.cff` and manuscript Data Availability section

## Verification after deploy

- GitHub Pages loads figure gallery and manuscript links
- Streamlit dashboard shows all four pages and Plotly charts
- `python3 scripts/run_public_release_audit.py` passes locally
- GitHub Actions workflow **Validate public release** passes on `main`
