#!/usr/bin/env python3
"""Build calibrated risk-calculator artifacts (Iteration 3).

Fits the GA + log-residual grouped-binomial mortality model (the manuscript's
primary deviation model) for cohort infant and fetal death on all available
years, then exports compact, auditable artifacts the Streamlit risk-calculator
page consumes at runtime:

  * risk_calculator_coefficients.csv  -- fitted model coefficients per endpoint,
  * risk_calculator_expected_weight.csv -- sex- and GA-specific expected
    birthweight (log-cubic curve) used to convert a weight into a relative
    size-for-GA residual,
  * risk_calculator_calibration.csv   -- decile calibration (predicted vs
    observed) summarizing reliability,
  * covariate_rate_ratios.csv         -- descriptive covariate rate ratios for an
    optional, clearly-labelled multiplicative adjustment.

Every quantity is a deterministic function of the public mortality surfaces.
No coefficients are hand-entered.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from extended_analysis_common import (  # noqa: E402
    APP_DATA,
    OUTCOME_SPECS,
    PROCESSED,
    fit_grouped_binomial,
    filtered_model_frame,
    load_fetal_surface,
    load_infant_surface,
    log_block,
    predict_on,
    update_metrics,
)


GA_MIN, GA_MAX = 24, 42


def _surface(outcome: str) -> pd.DataFrame:
    return load_infant_surface() if outcome == "Cohort infant death" else load_fetal_surface()


def build_coefficients() -> tuple[pd.DataFrame, pd.DataFrame]:
    coef_rows = []
    calib_rows = []
    for outcome, (deaths_col, denom_col) in OUTCOME_SPECS.items():
        surface = _surface(outcome)
        frame = filtered_model_frame(surface, deaths_col, denom_col)
        fit, x = fit_grouped_binomial(frame, denom_col, "residual")
        for term, value in fit.params.items():
            coef_rows.append({"outcome": outcome, "term": term, "coefficient": float(value)})

        preds = predict_on(fit, x.columns, frame, "residual")
        denom = frame[denom_col].to_numpy(float)
        obs = frame["death_rate"].to_numpy(float) * denom
        order = np.argsort(preds)
        cum = np.cumsum(denom[order])
        total = cum[-1]
        decile = np.searchsorted(cum, np.linspace(0, total, 11)[1:-1])
        bins = np.zeros(len(preds), dtype=int)
        sorted_bins = np.digitize(np.arange(len(preds)), decile)
        bins[order] = sorted_bins
        df = pd.DataFrame({"bin": bins, "denom": denom, "obs": obs, "pred": preds * denom})
        grp = df.groupby("bin").agg(denom=("denom", "sum"), obs=("obs", "sum"), pred=("pred", "sum")).reset_index()
        grp["observed_per_1000"] = 1000.0 * grp["obs"] / grp["denom"]
        grp["predicted_per_1000"] = 1000.0 * grp["pred"] / grp["denom"]
        grp["outcome"] = outcome
        grp["decile"] = grp["bin"] + 1
        calib_rows.append(grp[["outcome", "decile", "denom", "observed_per_1000", "predicted_per_1000"]])

    return pd.DataFrame(coef_rows), pd.concat(calib_rows, ignore_index=True)


def expected_weight_table() -> pd.DataFrame:
    df = pd.read_csv(PROCESSED / "sex_specific_ga_mean_birthweight.csv")
    out = df[df["ga_week"].between(GA_MIN, GA_MAX)][["sex", "ga_week", "expected_weight_g", "p10_g", "p50_g", "p90_g"]].copy()
    return out.sort_values(["sex", "ga_week"]).reset_index(drop=True)


def covariate_rate_ratios() -> pd.DataFrame:
    path = Path(__file__).resolve().parents[1] / "outputs" / "expanded_tables" / "expanded_table_covariate_rate_ratios.csv"
    cov = pd.read_csv(path)
    return cov[["outcome", "covariate", "level", "rate_ratio_vs_reference", "rate_per_1000"]].copy()


def main() -> None:
    log_block("Fitting calibrated risk-calculator models")
    coefficients, calibration = build_coefficients()
    expected = expected_weight_table()
    cov = covariate_rate_ratios()

    coefficients.to_csv(APP_DATA / "risk_calculator_coefficients.csv", index=False)
    calibration.to_csv(APP_DATA / "risk_calculator_calibration.csv", index=False)
    expected.to_csv(APP_DATA / "risk_calculator_expected_weight.csv", index=False)
    cov.to_csv(APP_DATA / "covariate_rate_ratios.csv", index=False)

    print(coefficients.to_string(index=False))
    print("\nCalibration (deciles):")
    print(calibration.to_string(index=False))

    # Calibration slope-ish summary metric: weighted correlation of obs vs pred.
    metrics = {}
    for outcome in calibration["outcome"].unique():
        sub = calibration[calibration["outcome"] == outcome]
        corr = float(np.corrcoef(sub["predicted_per_1000"], sub["observed_per_1000"])[0, 1])
        tag = "infant" if "infant" in outcome else "fetal"
        metrics[f"risk_calc_{tag}_calibration_decile_corr"] = corr
    update_metrics(metrics)
    print("\nRisk-calculator artifacts written to app_data/.")


if __name__ == "__main__":
    main()
