"""Calibrated perinatal risk calculator (Iteration 3).

Maps gestational age, sex, and birthweight (with optional descriptive covariate
adjustment) to cohort-infant and fetal mortality risk using the manuscript's
GA + log-residual grouped-binomial model. All coefficients, expected-weight
curves, calibration tables, and decision-curve net-benefit values are loaded
from the audited app_data artifacts; nothing is hard-coded.

This tool is a research and educational demonstration of the public-data
benchmark. It is not a validated clinical decision instrument.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dashboard_utils import load_csv  # noqa: E402


st.set_page_config(page_title="Risk Calculator", layout="wide")
st.title("Calibrated Perinatal Risk Calculator")
st.caption(
    "Gestational age + sex + birthweight (+ optional covariates) -> cohort infant "
    "and fetal mortality risk, from the GA + log-residual benchmark model."
)

st.warning(
    "Research and educational demonstration of the public-data benchmark only. "
    "This is not a validated clinical decision instrument and must not be used for "
    "individual patient care.",
    icon=None,
)

coef = load_csv("risk_calculator_coefficients.csv")
expected = load_csv("risk_calculator_expected_weight.csv")
calibration = load_csv("risk_calculator_calibration.csv")
cov = load_csv("covariate_rate_ratios.csv")
decision = load_csv("temporal_decision_curve.csv")

if coef.empty or expected.empty:
    st.error("Risk-calculator artifacts are missing. Run scripts/build_risk_calculator.py.")
    st.stop()


def sigmoid(z: float) -> float:
    return 1.0 / (1.0 + np.exp(-z))


def expected_row(sex: str, ga: int):
    sub = expected[(expected["sex"] == sex) & (expected["ga_week"] == ga)]
    return sub.iloc[0] if not sub.empty else None


def predict_per_1000(outcome: str, sex: str, ga: int, weight_g: float) -> float | None:
    row = expected_row(sex, ga)
    if row is None:
        return None
    exp_w = float(row["expected_weight_g"])
    rel = (weight_g - exp_w) / exp_w
    terms = {
        "const": 1.0,
        "ga": float(ga),
        "ga2": float(ga) ** 2,
        "sex_Male": 1.0 if sex == "Male" else 0.0,
        "relative_residual": rel,
        "abs_relative_residual": abs(rel),
    }
    sub = coef[coef["outcome"] == outcome]
    z = 0.0
    for _, r in sub.iterrows():
        z += float(r["coefficient"]) * terms.get(r["term"], 0.0)
    return 1000.0 * sigmoid(z)


col1, col2 = st.columns([1, 1.4])
with col1:
    st.subheader("Inputs")
    sex = st.radio("Sex", ["Female", "Male"], horizontal=True)
    ga = st.slider("Completed gestational weeks", 24, 42, 39)
    erow = expected_row(sex, ga)
    default_w = int(round(float(erow["p50_g"]))) if erow is not None else 3400
    weight = st.slider("Birthweight (g)", 300, 6000, default_w, step=50)

    if erow is not None:
        p10, p50, p90 = float(erow["p10_g"]), float(erow["p50_g"]), float(erow["p90_g"])
        if weight < p10:
            zone = "Below empirical p10 (small for gestational age)"
        elif weight > p90:
            zone = "Above empirical p90 (large for gestational age)"
        else:
            zone = "Empirical p10-p90 (appropriate for gestational age)"
        st.metric("Growth zone", zone)
        st.caption(f"Sex/GA reference: p10={p10:.0f} g, p50={p50:.0f} g, p90={p90:.0f} g")

    st.markdown("**Optional descriptive covariate adjustment**")
    st.caption(
        "Multiplies the baseline cell risk by descriptive (unadjusted) covariate "
        "rate ratios. These are population stratifications, not fitted interactions "
        "or causal effects."
    )
    chosen = {}
    if not cov.empty:
        for covariate in sorted(cov["covariate"].unique()):
            levels = ["(none)"] + sorted(cov[cov["covariate"] == covariate]["level"].unique())
            pick = st.selectbox(covariate, levels, key=f"cov_{covariate}")
            if pick != "(none)":
                chosen[covariate] = pick

with col2:
    st.subheader("Estimated mortality risk")
    for outcome in ["Cohort infant death", "Fetal death"]:
        base = predict_per_1000(outcome, sex, ga, weight)
        if base is None:
            continue
        mult = 1.0
        notes = []
        for covariate, level in chosen.items():
            sub = cov[(cov["outcome"] == outcome) & (cov["covariate"] == covariate) & (cov["level"] == level)]
            if not sub.empty:
                rr = float(sub.iloc[0]["rate_ratio_vs_reference"])
                mult *= rr
                notes.append(f"{covariate}={level} (RR {rr:.2f})")
        adjusted = base * mult
        label = outcome
        if notes:
            st.metric(label, f"{adjusted:.2f} per 1,000", delta=f"baseline {base:.2f}")
            st.caption("Descriptive adjustment: " + "; ".join(notes))
        else:
            st.metric(label, f"{base:.2f} per 1,000")

    # Risk vs birthweight curve for the chosen sex/GA.
    erow = expected_row(sex, ga)
    if erow is not None:
        weights = np.arange(500, 5500, 50)
        fig = go.Figure()
        for outcome in ["Cohort infant death", "Fetal death"]:
            ys = [predict_per_1000(outcome, sex, ga, float(w)) for w in weights]
            fig.add_trace(go.Scatter(x=weights, y=ys, mode="lines", name=outcome))
        fig.add_vline(x=weight, line_dash="dash", line_color="black")
        for q, name in [("p10_g", "p10"), ("p50_g", "p50"), ("p90_g", "p90")]:
            fig.add_vline(x=float(erow[q]), line_dash="dot", line_color="gray", annotation_text=name)
        fig.update_layout(
            title=f"Risk vs birthweight at {ga} weeks ({sex})",
            xaxis_title="Birthweight (g)",
            yaxis_title="Mortality (per 1,000)",
            height=420,
        )
        st.plotly_chart(fig, use_container_width=True)

if not calibration.empty:
    st.subheader("Model calibration (held-in deciles)")
    outcome = st.selectbox("Calibration outcome", sorted(calibration["outcome"].unique()))
    sub = calibration[calibration["outcome"] == outcome]
    fig = px.scatter(
        sub,
        x="predicted_per_1000",
        y="observed_per_1000",
        text="decile",
        labels={"predicted_per_1000": "Predicted per 1,000", "observed_per_1000": "Observed per 1,000"},
        title=f"Calibration by predicted-risk decile — {outcome}",
    )
    lim = max(sub["predicted_per_1000"].max(), sub["observed_per_1000"].max()) * 1.05
    fig.add_trace(go.Scatter(x=[0, lim], y=[0, lim], mode="lines", name="Ideal", line=dict(dash="dash")))
    fig.update_traces(textposition="top center")
    fig.update_layout(height=440)
    st.plotly_chart(fig, use_container_width=True)

if not decision.empty:
    st.subheader("Decision-curve net benefit")
    st.caption(
        "Net benefit by risk threshold from temporal validation, supporting use of "
        "the growth-deviation model for risk stratification."
    )
    st.dataframe(decision, use_container_width=True)
