"""Public audit dashboard for the fetal-growth benchmark project.

The dashboard uses lightweight generated summary files in app_data/ and
app_assets/. It does not load raw NCHS fixed-width files and does not create
new analytic results.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dashboard_utils import load_headline_metrics, public_links, run_release_audit  # noqa: E402


st.set_page_config(
    page_title="Public-Use Fetal-Growth Benchmark",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

links = public_links()

with st.sidebar:
    st.markdown("### Public audit surfaces")
    if links.get("github"):
        st.link_button("GitHub repository", links["github"], use_container_width=True)
    if links.get("streamlit"):
        st.link_button("Streamlit dashboard", links["streamlit"], use_container_width=True)
    if links.get("github_pages"):
        st.link_button("Static audit page", links["github_pages"], use_container_width=True)
    if links.get("manuscript_pdf"):
        st.link_button("Manuscript PDF", links["manuscript_pdf"], use_container_width=True)
    st.divider()
    st.caption(
        "Use the pages above for interactive tables, charts, model benchmarks, "
        "and provenance receipts."
    )

st.title("Public-Use Fetal-Growth Benchmark")
st.caption(
    "A reproducible record-level-derived NCHS aggregate-cell benchmark for "
    "birthweight-for-gestational-age deviations, birth-cohort infant mortality, "
    "and delivery-based fetal mortality."
)

st.markdown(
    """
This dashboard summarizes **generated outputs** from the manuscript package.
Reported outcome data originate from public National Center for Health Statistics
source files and deterministic analysis scripts. No simulated, invented, manually
typed, or placeholder outcome values are used in reported analyses.

The Binary Cellular Analysis (BCA) component is an equation-level, dimensionless
biomass **proxy benchmark**. It is not interpreted here as a direct cell-count
measurement, mechanistic proof, causal model, or clinical replacement for existing
fetal-growth standards.
"""
)

metrics = load_headline_metrics()
cols = st.columns(len(metrics))
for col, (label, value) in zip(cols, metrics.items(), strict=False):
    col.metric(label, value)

st.subheader("Headline findings")
left, right = st.columns(2)
with left:
    st.info(
        "**Below empirical p10:** 3.45× higher birth-cohort infant mortality and "
        "5.21× higher fetal mortality than the p10–p90 reference band."
    )
    st.success(
        "**BCA proxy validation:** temporal AUC matched the log-residual model "
        "(cohort infant 0.777 vs 0.777; fetal 0.879 vs 0.879)."
    )
with right:
    st.warning(
        "**Above-p90 endpoint asymmetry:** cohort infant RR 1.025 vs fetal RR 1.315. "
        "This is a descriptive endpoint-comparison signal, not a causal claim."
    )
    st.info(
        "**Calibration:** highest BCA-predicted risk decile captured 52.6% of cohort "
        "infant deaths and 73.7% of fetal deaths in held-out years."
    )

with st.expander("Release verification status", expanded=False):
    if st.button("Run lightweight public-release audit", type="primary"):
        with st.spinner("Running audit checks..."):
            passed, output = run_release_audit()
        if passed:
            st.success("Public release audit passed.")
        else:
            st.error("Public release audit failed.")
        st.code(output)

st.markdown("---")
st.markdown(
    """
### Navigate the dashboard

| Page | Purpose |
|------|---------|
| **Overview** | Count flow, growth-zone rate ratios, descriptive stratification |
| **Interactive Explorer** | Filterable charts for rate ratios and mortality surfaces |
| **Model Benchmarks** | In-sample and temporal model comparison with AUC charts |
| **Audit & Provenance** | Source manifests, regeneration commands, download links |

### Regeneration (local full analysis)

```bash
python3 scripts/check_public_data_package.py
python3 scripts/check_zip_integrity.py
python3 scripts/run_expanded_public_data_analysis.py
python3 scripts/verify_manuscript_claims.py
python3 scripts/generate_release_manifest.py
```
"""
)
