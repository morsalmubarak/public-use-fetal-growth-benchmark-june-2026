"""Audit trail, manifests, and downloadable receipts."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dashboard_utils import DOCS, load_csv, public_links  # noqa: E402


st.set_page_config(page_title="Audit & Provenance", layout="wide")
st.title("Audit & Provenance")
st.caption("Trace reported values from public source files to dashboard outputs.")

links = public_links()
if links:
    st.markdown("### Public deployment links")
    for label, key in [
        ("GitHub repository", "github"),
        ("GitHub Pages audit page", "github_pages"),
        ("Manuscript PDF", "manuscript_pdf"),
    ]:
        url = links.get(key)
        if url:
            st.markdown(f"- [{label}]({url})")

st.subheader("Dashboard summary tables")
for name in sorted((ROOT / "app_data").glob("*.csv")):
    with st.expander(name.name):
        st.dataframe(load_csv(name.name), use_container_width=True)
        st.download_button(
            f"Download {name.name}",
            data=name.read_bytes(),
            file_name=name.name,
            mime="text/csv",
        )

manifest = DOCS / "provenance" / "public_release_manifest_20260603.csv"
if manifest.exists():
    st.subheader("Public release manifest (SHA-256)")
    st.download_button(
        "Download public_release_manifest_20260603.csv",
        data=manifest.read_bytes(),
        file_name="public_release_manifest_20260603.csv",
        mime="text/csv",
    )
    st.caption(str(manifest.relative_to(ROOT)))

st.markdown(
    """
### Core audit materials

- `docs/provenance/public_data_manifest.csv`
- `docs/provenance/complete_analysis_audit_trail.md`
- `docs/provenance/source_to_result_map.csv`
- `docs/provenance/public_audit_protocol.md`
- `docs/provenance/final_release_verification_report.md`
- `scripts/run_expanded_public_data_analysis.py`
- `scripts/verify_manuscript_claims.py`

### External audit protocol

Follow `docs/provenance/public_audit_protocol.md` for step-by-step verification
without raw ZIP files (dashboard + manifest path) or with full local regeneration.

### Interpretation boundary

This public-data package does **not** establish individual-level causality,
cellular mechanism, clinical replacement of existing growth standards, or a
prospective fetuses-at-risk survival hazard.
"""
)
