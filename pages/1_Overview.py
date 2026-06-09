"""Overview tables and headline mortality summaries."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dashboard_utils import load_csv  # noqa: E402


st.set_page_config(page_title="Overview", layout="wide")
st.title("Overview")
st.caption("Source-to-analysis count flow and growth-zone mortality summaries.")

show_table = lambda title, filename: (
    st.subheader(title),
    st.dataframe(load_csv(filename), use_container_width=True)
    if not load_csv(filename).empty
    else st.warning(f"Missing dashboard table: {filename}"),
)

show_table("Source-to-analysis count flow", "count_flow.csv")
show_table("Growth-zone mortality rate ratios", "growth_zone_rate_ratios.csv")
show_table("Descriptive race/ethnicity stratification", "descriptive_race_ethnicity_rates.csv")

st.info(
    "Race/ethnicity stratification is descriptive, unadjusted, and treated as "
    "social/clinical stratification rather than genetic explanation."
)

show_table("Denominator concordance", "denominator_concordance.csv")
