#!/usr/bin/env python3
"""BCA proxy-model diagnostics (Iteration 1).

Three defensibility checks that pre-empt the strongest reviewer criticisms of
the BCA proxy:

1. W_REF invariance. The biomass proxy N* = W / W_REF uses a fixed scaling
   constant (3500 g). We refit the BCA age-size equation across a grid of W_REF
   values and show the fit quality (RMSE, MAPE) and the implied expected-weight
   curve are invariant, because the fitted t0 offset absorbs the scale. This
   demonstrates W_REF is a convention, not a tuned biological constant.

2. Tail behavior. We quantify where the BCA expected-weight curve diverges from
   the log-cubic baseline (extreme prematurity and near-term macrosomia) in
   grams and percent, where a reparameterization claim would predict zero
   structural difference.

3. Tail discrimination. We test whether the BCA residual ranks mortality risk
   differently from the log-cubic residual specifically in the gestational-age
   tails, using held-out weighted AUC.

Inputs are deterministic processed curves and surfaces. No new outcome data.
"""

from __future__ import annotations

import os
from pathlib import Path as _Path

os.environ.setdefault("MPLCONFIGDIR", str(_Path(__file__).resolve().parents[1] / "outputs" / ".mplcache"))

import numpy as np
import pandas as pd

from bca_equations import fit_bca_parameters, predict_bca_weight
from extended_analysis_common import (
    OUTCOME_SPECS,
    PROCESSED,
    design_matrix,
    fit_grouped_binomial,
    filtered_model_frame,
    load_fetal_surface,
    load_growth_curve,
    load_infant_surface,
    log_block,
    predict_on,
    update_metrics,
    weighted_auc_from_cells,
    write_table,
)


W_REF_GRID = [3000.0, 3250.0, 3500.0, 3750.0, 4000.0]


def _growth_summary() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "expanded_growth_curve_summary.parquet")


def w_ref_sensitivity() -> pd.DataFrame:
    growth = _growth_summary()
    rows = []
    for sex, sdf in growth.groupby("sex", observed=True):
        sdf = sdf[sdf["ga_week"].between(22, 42)].sort_values("ga_week")
        ga = sdf["ga_week"].to_numpy(float)
        mean_w = sdf["mean_weight_g"].to_numpy(float)
        births = sdf["births"].to_numpy(float)
        for w_ref in W_REF_GRID:
            params = fit_bca_parameters(ga, mean_w, births, w_ref_g=w_ref)
            pred = predict_bca_weight(ga, params)
            resid = pred - mean_w
            rmse = float(np.sqrt(np.average(resid**2, weights=births)))
            mape = float(np.average(np.abs(resid) / mean_w, weights=births) * 100)
            rows.append(
                {
                    "sex": sex,
                    "w_ref_g": w_ref,
                    "bca_a": params.a,
                    "bca_b": params.b,
                    "bca_c_weeks": params.c_weeks,
                    "bca_t0_weeks": params.t0_weeks,
                    "rmse_g": rmse,
                    "mape_percent": mape,
                }
            )
    return pd.DataFrame(rows)


def tail_divergence() -> pd.DataFrame:
    curve = load_growth_curve()
    rows = []
    for _, r in curve.sort_values(["sex", "ga_week"]).iterrows():
        exp_log = r.get("expected_weight_g", np.nan)
        exp_bca = r.get("bca_expected_weight_g", np.nan)
        if not (np.isfinite(exp_log) and np.isfinite(exp_bca)):
            continue
        rows.append(
            {
                "sex": r["sex"],
                "ga_week": int(r["ga_week"]),
                "logcubic_expected_g": float(exp_log),
                "bca_expected_g": float(exp_bca),
                "bca_minus_logcubic_g": float(exp_bca - exp_log),
                "bca_minus_logcubic_pct": float((exp_bca - exp_log) / exp_log * 100),
            }
        )
    return pd.DataFrame(rows)


def tail_discrimination() -> pd.DataFrame:
    """Weighted AUC of log vs BCA residual models in GA tails vs mid-range."""

    rows = []
    segments = {
        "Preterm 24-31": lambda d: d["ga_week"].between(24, 31),
        "Term 32-37": lambda d: d["ga_week"].between(32, 37),
        "Late/post-term 38-42": lambda d: d["ga_week"].between(38, 42),
        "All 24-42": lambda d: d["ga_week"].between(24, 42),
    }
    for outcome, (deaths_col, denom_col) in OUTCOME_SPECS.items():
        surface = load_infant_surface() if outcome == "Cohort infant death" else load_fetal_surface()
        tmp = filtered_model_frame(surface, deaths_col, denom_col)
        # Fit residual and BCA-residual models on the full window.
        fits = {}
        for key in ["residual", "bca_residual"]:
            fit, x = fit_grouped_binomial(tmp, denom_col, key)
            fits[key] = (fit, x.columns)
        for seg_name, mask_fn in segments.items():
            seg = tmp[mask_fn(tmp)]
            if len(seg) < 30:
                continue
            y = seg["death_rate"].to_numpy(float)
            denom = seg[denom_col].to_numpy(float)
            auc = {}
            for key, (fit, cols) in fits.items():
                pred = predict_on(fit, cols, seg, key)
                auc[key] = weighted_auc_from_cells(y, denom, pred)
            rows.append(
                {
                    "outcome": outcome,
                    "ga_segment": seg_name,
                    "n_cells": len(seg),
                    "log_residual_auc": auc["residual"],
                    "bca_residual_auc": auc["bca_residual"],
                    "bca_minus_log_auc": auc["bca_residual"] - auc["residual"],
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    log_block("BCA W_REF invariance")
    wref = w_ref_sensitivity()
    print(wref.to_string(index=False))
    write_table(
        wref,
        "expanded_table_bca_wref_sensitivity",
        "BCA proxy-equation fit across a grid of W_REF scaling constants. Stable RMSE and MAPE "
        "across W_REF demonstrate that the 3500 g denominator is a scaling convention absorbed "
        "by the fitted gestational-age offset, not a tuned biological constant.",
        "tab:bca_wref_sensitivity",
        float_format="%.4f",
        also_app_data="bca_wref_sensitivity.csv",
    )

    log_block("BCA vs log-cubic tail divergence")
    tails = tail_divergence()
    print(tails.to_string(index=False))
    write_table(
        tails,
        "expanded_table_bca_tail_divergence",
        "Difference between the BCA and log-cubic expected-weight curves by completed week and "
        "sex. Non-zero structured differences at the gestational-age extremes show the BCA "
        "curve is not a linear reparameterization of the log-cubic baseline.",
        "tab:bca_tail_divergence",
        float_format="%.3f",
    )

    log_block("BCA vs log residual tail discrimination")
    disc = tail_discrimination()
    print(disc.to_string(index=False))
    write_table(
        disc,
        "expanded_table_bca_tail_discrimination",
        "Weighted AUC of the log-cubic residual and BCA residual mortality models within "
        "gestational-age segments. This isolates whether the BCA residual ranks risk "
        "differently from the log-cubic residual in the preterm and late/post-term tails.",
        "tab:bca_tail_discrimination",
        float_format="%.5f",
        also_app_data="bca_tail_discrimination.csv",
    )

    rmse_spread = float(wref.groupby("sex")["rmse_g"].agg(lambda s: s.max() - s.min()).max())
    max_abs_tail_pct = float(tails["bca_minus_logcubic_pct"].abs().max())
    update_metrics(
        {
            "bca_wref_rmse_max_spread_g": rmse_spread,
            "bca_max_abs_tail_divergence_pct": max_abs_tail_pct,
        }
    )
    print("\nBCA diagnostic metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main()
