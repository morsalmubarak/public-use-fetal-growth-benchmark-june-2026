"""Interactive charts for growth-zone and mortality surfaces."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dashboard_utils import ASSETS, load_csv  # noqa: E402


st.set_page_config(page_title="Interactive Explorer", layout="wide")
st.title("Interactive Explorer")
st.caption("Filterable rate-ratio charts and manuscript figure gallery.")

rr = load_csv("growth_zone_rate_ratios.csv")
if rr.empty:
    st.warning("Growth-zone rate-ratio table is unavailable.")
else:
    outcomes = sorted(rr["outcome"].dropna().unique())
    selected = st.multiselect(
        "Mortality endpoints",
        outcomes,
        default=outcomes,
    )
    subset = rr[rr["outcome"].isin(selected)].copy()
    subset["zone_label"] = subset["growth_zone"].str.replace("Empirical ", "", regex=False)

    fig = px.bar(
        subset,
        x="zone_label",
        y="rate_ratio_vs_p10_p90",
        color="outcome",
        barmode="group",
        error_y="rr_95ci_upper",
        error_y_minus=subset["rate_ratio_vs_p10_p90"] - subset["rr_95ci_lower"],
        labels={
            "zone_label": "Growth zone",
            "rate_ratio_vs_p10_p90": "Rate ratio vs p10–p90",
            "outcome": "Endpoint",
        },
        title="Empirical growth-zone mortality rate ratios",
    )
    fig.add_hline(y=1.0, line_dash="dash", line_color="#666")
    fig.update_layout(height=480, legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Rate and denominator detail")
    st.dataframe(subset, use_container_width=True)

st.subheader("Mortality and density surfaces")
col1, col2 = st.columns(2)
figures = [
    ("Live-birth density", "live_birth_density.png", col1),
    ("Birth-cohort infant mortality", "infant_mortality_surface.png", col2),
    ("Delivery-based fetal mortality", "fetal_mortality_surface.png", col1),
    ("Growth-zone rate ratios (static)", "growth_zone_rate_ratios.png", col2),
]
for title, filename, col in figures:
    path = ASSETS / filename
    with col:
        st.markdown(f"**{title}**")
        if path.exists():
            st.image(str(path), use_container_width=True)
        else:
            st.warning(f"Missing figure: {filename}")
