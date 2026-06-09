#!/usr/bin/env python3
"""Formal inference for the fetal-growth benchmark (Iteration 1).

Adds two rigor layers that the descriptive tables did not provide:

1. Cluster bootstrap confidence intervals on temporal-validation AUC
   *differences* between growth-deviation models (does GA+BCA or GA+BW-surface
   beat GA+log residual out of sample, or do the intervals cross zero?).

2. A formally tested endpoint asymmetry. The descriptive above-p90 result
   (fetal RR > infant RR) is converted into a tested quantity via:
   (a) a ratio-of-rate-ratios (RoR) with a delta-method 95% CI, and
   (b) a pooled grouped-binomial GLM with a growth-zone x endpoint interaction,
       reporting the interaction estimate, 95% CI, and p-value.

All inputs are the deterministic processed surfaces. Bootstrap uses a fixed
seed so the reported intervals are reproducible.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from extended_analysis_common import (
    MODEL_LABELS,
    OUTCOME_SPECS,
    design_matrix,
    fit_grouped_binomial,
    filtered_model_frame,
    load_fetal_surface,
    load_infant_surface,
    log_block,
    predict_on,
    update_metrics,
    weighted_auc_from_cells,
    write_table,
)


SEED = 20260609
N_BOOT = 2000

TEMPORAL_SPLIT = {
    "Cohort infant death": (list(range(2016, 2021)), [2021, 2022, 2023]),
    "Fetal death": (list(range(2016, 2022)), [2022, 2023, 2024]),
}

COMPARISONS = [
    ("GA + BCA residual", "GA + log residual"),
    ("GA + BW surface", "GA + log residual"),
    ("GA + BCA residual", "GA + p10/p90"),
    ("GA + log residual", "GA + p10/p90"),
]

LABEL_TO_KEY = {v: k for k, v in MODEL_LABELS.items()}


def _surface(outcome: str) -> pd.DataFrame:
    return load_infant_surface() if outcome == "Cohort infant death" else load_fetal_surface()


def bootstrap_auc_differences() -> pd.DataFrame:
    rows = []
    for outcome, (deaths_col, denom_col) in OUTCOME_SPECS.items():
        surface = _surface(outcome)
        tmp = filtered_model_frame(surface, deaths_col, denom_col)
        train_years, valid_years = TEMPORAL_SPLIT[outcome]
        train = tmp[tmp["year"].isin(train_years)].copy()
        valid = tmp[tmp["year"].isin(valid_years)].copy()

        # Fit each model once on the training period; cache validation predictions.
        preds: dict[str, np.ndarray] = {}
        for label, key in LABEL_TO_KEY.items():
            fit, x = fit_grouped_binomial(train, denom_col, key)
            preds[label] = predict_on(fit, x.columns, valid, key)

        y_valid = valid["death_rate"].to_numpy(float)
        denom = valid[denom_col].to_numpy(float)
        n = len(valid)
        rng = np.random.default_rng(SEED)

        # Precompute observed AUCs.
        observed_auc = {label: weighted_auc_from_cells(y_valid, denom, preds[label]) for label in preds}

        # Cluster bootstrap: resample validation cells (the clustered unit) with
        # replacement, recompute paired AUC differences.
        boot_idx = [rng.integers(0, n, size=n) for _ in range(N_BOOT)]
        for model_a, model_b in COMPARISONS:
            diff_obs = observed_auc[model_a] - observed_auc[model_b]
            diffs = np.empty(N_BOOT)
            for b, idx in enumerate(boot_idx):
                ya = y_valid[idx]
                da = denom[idx]
                auc_a = weighted_auc_from_cells(ya, da, preds[model_a][idx])
                auc_b = weighted_auc_from_cells(ya, da, preds[model_b][idx])
                diffs[b] = auc_a - auc_b
            diffs = diffs[np.isfinite(diffs)]
            lo, hi = np.percentile(diffs, [2.5, 97.5])
            p_two_sided = 2.0 * min((diffs <= 0).mean(), (diffs >= 0).mean())
            rows.append(
                {
                    "outcome": outcome,
                    "comparison": f"{model_a} vs {model_b}",
                    "auc_a": observed_auc[model_a],
                    "auc_b": observed_auc[model_b],
                    "auc_difference": diff_obs,
                    "boot_ci_lower": float(lo),
                    "boot_ci_upper": float(hi),
                    "boot_p_value": float(min(1.0, p_two_sided)),
                    "crosses_zero": bool(lo <= 0 <= hi),
                    "n_validation_cells": n,
                    "n_bootstrap": N_BOOT,
                }
            )
    return pd.DataFrame(rows)


def _zone_aggregate(surface: pd.DataFrame, deaths_col: str, denom_col: str) -> pd.DataFrame:
    tmp = surface[(surface["ga_week"].between(24, 42)) & (surface[denom_col] > 0)].copy()
    grouped = tmp.groupby("growth_zone", observed=True).agg(
        deaths=(deaths_col, "sum"), denominator=(denom_col, "sum")
    )
    return grouped


def _log_rr_se(deaths: float, denom: float, ref_deaths: float, ref_denom: float) -> float:
    return float(np.sqrt(max(0.0, 1 / deaths - 1 / denom + 1 / ref_deaths - 1 / ref_denom)))


def ratio_of_rate_ratios() -> pd.DataFrame:
    """RoR = fetal RR / infant RR for each non-reference zone, delta-method CI."""

    infant = _zone_aggregate(load_infant_surface(), "infant_deaths", "infant_denominator_births")
    fetal = _zone_aggregate(load_fetal_surface(), "fetal_deaths", "denominator_births_plus_fetal_deaths")
    ref = "Empirical p10-p90"
    rows = []
    for zone in ["Below empirical p10", "Above empirical p90"]:
        # Infant
        i_d, i_n = infant.loc[zone, "deaths"], infant.loc[zone, "denominator"]
        i_rd, i_rn = infant.loc[ref, "deaths"], infant.loc[ref, "denominator"]
        rr_i = (i_d / i_n) / (i_rd / i_rn)
        se_i = _log_rr_se(i_d, i_n, i_rd, i_rn)
        # Fetal
        f_d, f_n = fetal.loc[zone, "deaths"], fetal.loc[zone, "denominator"]
        f_rd, f_rn = fetal.loc[ref, "deaths"], fetal.loc[ref, "denominator"]
        rr_f = (f_d / f_n) / (f_rd / f_rn)
        se_f = _log_rr_se(f_d, f_n, f_rd, f_rn)
        # RoR (fetal / infant)
        log_ror = np.log(rr_f) - np.log(rr_i)
        se_ror = np.sqrt(se_i**2 + se_f**2)
        z = log_ror / se_ror
        p = float(2 * stats.norm.sf(abs(z))) if se_ror > 0 else np.nan
        rows.append(
            {
                "growth_zone": zone,
                "infant_rate_ratio": rr_i,
                "fetal_rate_ratio": rr_f,
                "ratio_of_rate_ratios_fetal_over_infant": float(np.exp(log_ror)),
                "ror_95ci_lower": float(np.exp(log_ror - 1.96 * se_ror)),
                "ror_95ci_upper": float(np.exp(log_ror + 1.96 * se_ror)),
                "z_statistic": float(z),
                "p_value": p,
            }
        )
    return pd.DataFrame(rows)


def pooled_interaction_model() -> pd.DataFrame:
    """Grouped-binomial GLM pooling endpoints with zone x endpoint interaction."""

    infant = load_infant_surface()
    fetal = load_fetal_surface()
    frames = []
    for outcome, df, deaths_col, denom_col in [
        ("infant", infant, "infant_deaths", "infant_denominator_births"),
        ("fetal", fetal, "fetal_deaths", "denominator_births_plus_fetal_deaths"),
    ]:
        tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] > 0)].copy()
        tmp = tmp[np.isfinite(tmp[deaths_col]) & (tmp[deaths_col] >= 0) & (tmp[deaths_col] <= tmp[denom_col])]
        sub = pd.DataFrame(
            {
                "events": tmp[deaths_col].to_numpy(float),
                "denominator": tmp[denom_col].to_numpy(float),
                "growth_zone": tmp["growth_zone"].astype(str).to_numpy(),
                "ga": tmp["ga_week"].astype(float).to_numpy(),
                "endpoint": outcome,
            }
        )
        frames.append(sub)
    pooled = pd.concat(frames, ignore_index=True)
    pooled = pooled[pooled["denominator"] > 0].copy()
    pooled["death_rate"] = pooled["events"] / pooled["denominator"]

    zone_d = pd.get_dummies(pooled["growth_zone"], prefix="zone", dtype=float)
    # Drop reference zone (p10-p90).
    ref_col = "zone_Empirical p10-p90"
    if ref_col in zone_d.columns:
        zone_d = zone_d.drop(columns=[ref_col])
    endpoint_fetal = (pooled["endpoint"] == "fetal").astype(float).rename("endpoint_fetal")
    x = pd.DataFrame({"const": 1.0, "ga": pooled["ga"], "ga2": pooled["ga"] ** 2})
    x = pd.concat([x, zone_d, endpoint_fetal], axis=1)
    for zcol in zone_d.columns:
        x[f"{zcol}_x_fetal"] = zone_d[zcol].to_numpy() * endpoint_fetal.to_numpy()
    x = x.astype(float)

    fit = sm.GLM(
        pooled["death_rate"].to_numpy(float),
        x,
        family=sm.families.Binomial(),
        var_weights=pooled["denominator"].to_numpy(float),
    ).fit(maxiter=200)

    rows = []
    params = fit.params
    conf = fit.conf_int()
    pvals = fit.pvalues
    for term in x.columns:
        if term == "const":
            continue
        rows.append(
            {
                "term": term,
                "log_estimate": float(params[term]),
                "estimate_ratio_scale": float(np.exp(params[term])),
                "ci_lower_ratio": float(np.exp(conf.loc[term, 0])),
                "ci_upper_ratio": float(np.exp(conf.loc[term, 1])),
                "p_value": float(pvals[term]),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    log_block("Bootstrap AUC differences (temporal validation)")
    auc_diff = bootstrap_auc_differences()
    print(auc_diff.to_string(index=False))
    write_table(
        auc_diff,
        "expanded_table_auc_difference_bootstrap",
        "Cluster-bootstrap 95% confidence intervals on temporal-validation weighted-AUC "
        "differences between growth-deviation models. Intervals crossing zero indicate no "
        "out-of-sample discrimination difference.",
        "tab:auc_difference_bootstrap",
        float_format="%.5f",
        also_app_data="auc_difference_bootstrap.csv",
    )

    log_block("Ratio-of-rate-ratios (endpoint asymmetry)")
    ror = ratio_of_rate_ratios()
    print(ror.to_string(index=False))
    write_table(
        ror,
        "expanded_table_ratio_of_rate_ratios",
        "Endpoint asymmetry test. The ratio-of-rate-ratios (fetal rate ratio divided by "
        "cohort infant rate ratio) with a delta-method 95% confidence interval and z-test "
        "formally tests whether a growth zone carries different relative risk for fetal "
        "versus birth-cohort infant mortality.",
        "tab:ratio_of_rate_ratios",
        float_format="%.4f",
        also_app_data="ratio_of_rate_ratios.csv",
    )

    log_block("Pooled zone x endpoint interaction GLM")
    interaction = pooled_interaction_model()
    print(interaction.to_string(index=False))
    write_table(
        interaction,
        "expanded_table_zone_endpoint_interaction",
        "Pooled grouped-binomial GLM across cohort infant and fetal endpoints with a "
        "growth-zone x endpoint interaction. The interaction terms test whether growth-zone "
        "effects differ by endpoint after adjusting for gestational age.",
        "tab:zone_endpoint_interaction",
        float_format="%.4f",
    )

    # Headline metrics for the manuscript claim verifier.
    above = ror[ror["growth_zone"] == "Above empirical p90"].iloc[0]
    below = ror[ror["growth_zone"] == "Below empirical p10"].iloc[0]
    bca_vs_log = auc_diff[
        (auc_diff["outcome"] == "Fetal death")
        & (auc_diff["comparison"] == "GA + BCA residual vs GA + log residual")
    ].iloc[0]
    surf_vs_log_inf = auc_diff[
        (auc_diff["outcome"] == "Cohort infant death")
        & (auc_diff["comparison"] == "GA + BW surface vs GA + log residual")
    ].iloc[0]
    fetal_above_x = interaction[interaction["term"] == "zone_Above empirical p90_x_fetal"]
    update_metrics(
        {
            "above_p90_ror_fetal_over_infant": above["ratio_of_rate_ratios_fetal_over_infant"],
            "above_p90_ror_ci_low": above["ror_95ci_lower"],
            "above_p90_ror_ci_high": above["ror_95ci_upper"],
            "above_p90_ror_p_value": above["p_value"],
            "below_p10_ror_fetal_over_infant": below["ratio_of_rate_ratios_fetal_over_infant"],
            "below_p10_ror_ci_low": below["ror_95ci_lower"],
            "below_p10_ror_ci_high": below["ror_95ci_upper"],
            "fetal_bca_minus_log_auc": bca_vs_log["auc_difference"],
            "fetal_bca_minus_log_ci_low": bca_vs_log["boot_ci_lower"],
            "fetal_bca_minus_log_ci_high": bca_vs_log["boot_ci_upper"],
            "fetal_bca_minus_log_crosses_zero": float(bool(bca_vs_log["crosses_zero"])),
            "infant_surface_minus_log_auc": surf_vs_log_inf["auc_difference"],
            "infant_surface_minus_log_ci_low": surf_vs_log_inf["boot_ci_lower"],
            "infant_surface_minus_log_ci_high": surf_vs_log_inf["boot_ci_upper"],
            "above_p90_interaction_ratio_scale": float(fetal_above_x["estimate_ratio_scale"].iloc[0])
            if not fetal_above_x.empty
            else float("nan"),
            "above_p90_interaction_p_value": float(fetal_above_x["p_value"].iloc[0])
            if not fetal_above_x.empty
            else float("nan"),
        }
    )
    print("\nInference metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main()
