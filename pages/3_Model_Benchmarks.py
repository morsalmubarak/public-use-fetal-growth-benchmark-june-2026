"""Model comparison and temporal validation benchmarks."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dashboard_utils import load_csv  # noqa: E402


st.set_page_config(page_title="Model Benchmarks", layout="wide")
st.title("Model Benchmarks")
st.caption("In-sample aggregate-cell models and held-out temporal validation.")

model_cmp = load_csv("model_comparison.csv")
temporal = load_csv("temporal_validation.csv")

if not model_cmp.empty:
    st.subheader("In-sample weighted AUC")
    outcome = st.selectbox(
        "Outcome",
        sorted(model_cmp["outcome"].unique()),
        key="insample_outcome",
    )
    subset = model_cmp[model_cmp["outcome"] == outcome]
    fig = px.bar(
        subset,
        x="model",
        y="weighted_auc",
        text=subset["weighted_auc"].map(lambda v: f"{v:.3f}"),
        labels={"model": "Model", "weighted_auc": "Weighted AUC"},
        title=f"In-sample model comparison — {outcome}",
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(height=420, xaxis_tickangle=-25)
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(subset, use_container_width=True)

if not temporal.empty:
    st.subheader("Temporal validation weighted AUC")
    outcome = st.selectbox(
        "Outcome",
        sorted(temporal["outcome"].unique()),
        key="temporal_outcome",
    )
    subset = temporal[temporal["outcome"] == outcome]
    fig = px.bar(
        subset,
        x="model",
        y="validation_weighted_auc",
        color="validation_design",
        barmode="group",
        text=subset["validation_weighted_auc"].map(lambda v: f"{v:.3f}"),
        labels={
            "model": "Model",
            "validation_weighted_auc": "Validation AUC",
            "validation_design": "Design",
        },
        title=f"Temporal validation — {outcome}",
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(height=420, xaxis_tickangle=-25)
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(subset, use_container_width=True)

st.subheader("Decision-curve and BCA parameters")
st.dataframe(load_csv("temporal_decision_curve.csv"), use_container_width=True)
st.dataframe(load_csv("bca_proxy_parameters.csv"), use_container_width=True)
st.info(
    "BCA parameters are public-data curve-fit quantities. They are not reported "
    "as direct cellular measurements."
)
