#!/usr/bin/env python3
"""COVID-era natural experiment on the growth-mortality relationship (Iteration 2).

The pandemic was an abrupt, exogenous shock to obstetric care, stillbirth
surveillance, and the birth cohort. This module tests whether the
birthweight-for-gestational-age growth-mortality relationship *shifted* across
three periods:

  * pre-pandemic   (2016-2019)
  * pandemic       (2020-2021)
  * post-pandemic  (2022 onward)

Two complementary tests are reported:
  1. Period-specific growth-zone rate ratios (below-p10, above-p90) with
     delta-method confidence intervals, plus a ratio-of-rate-ratios shift test
     comparing the pandemic period to the pre-pandemic period.
  2. Transportability of the pre-pandemic growth model: a GA + log-residual
     grouped-binomial model is fit on 2016-2019 and its weighted AUC is measured
     within each period, asking whether a pre-pandemic risk model still
     discriminated during and after the shock.

All inputs are the deterministic processed mortality surfaces. No values are
fabricated.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

from extended_analysis_common import (  # noqa: E402
    OUTCOME_SPECS,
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


GA_MIN, GA_MAX = 24, 42
REF_ZONE = "Empirical p10-p90"

PERIODS = {
    "Cohort infant death": {
        "Pre-pandemic (2016-2019)": list(range(2016, 2020)),
        "Pandemic (2020-2021)": [2020, 2021],
        "Post-pandemic (2022-2023)": [2022, 2023],
    },
    "Fetal death": {
        "Pre-pandemic (2016-2019)": list(range(2016, 2020)),
        "Pandemic (2020-2021)": [2020, 2021],
        "Post-pandemic (2022-2024)": [2022, 2023, 2024],
    },
}


def _surface(outcome: str) -> pd.DataFrame:
    return load_infant_surface() if outcome == "Cohort infant death" else load_fetal_surface()


def _log_rr_se(d: float, n: float, rd: float, rn: float) -> float:
    return float(np.sqrt(max(0.0, 1 / d - 1 / n + 1 / rd - 1 / rn)))


def period_zone_rate_ratios() -> pd.DataFrame:
    rows = []
    for outcome, (deaths_col, denom_col) in OUTCOME_SPECS.items():
        surface = _surface(outcome)
        tmp = surface[(surface["ga_week"].between(GA_MIN, GA_MAX)) & (surface[denom_col] > 0)].copy()
        for period, years in PERIODS[outcome].items():
            sub = tmp[tmp["year"].isin(years)]
            agg = sub.groupby("growth_zone", observed=True).agg(
                deaths=(deaths_col, "sum"), denom=(denom_col, "sum")
            )
            if REF_ZONE not in agg.index:
                continue
            rd, rn = agg.loc[REF_ZONE, "deaths"], agg.loc[REF_ZONE, "denom"]
            for zone in ["Below empirical p10", "Above empirical p90"]:
                if zone not in agg.index:
                    continue
                d, n = agg.loc[zone, "deaths"], agg.loc[zone, "denom"]
                rr = (d / n) / (rd / rn)
                se = _log_rr_se(d, n, rd, rn)
                rows.append(
                    {
                        "outcome": outcome,
                        "period": period,
                        "growth_zone": zone,
                        "deaths": float(d),
                        "denominator": float(n),
                        "rate_per_1000": 1000.0 * d / n,
                        "rate_ratio_vs_reference": rr,
                        "rr_95ci_lower": float(np.exp(np.log(rr) - 1.96 * se)),
                        "rr_95ci_upper": float(np.exp(np.log(rr) + 1.96 * se)),
                        "log_rr": float(np.log(rr)),
                        "log_rr_se": se,
                    }
                )
    return pd.DataFrame(rows)


def shift_tests(zone_rr: pd.DataFrame) -> pd.DataFrame:
    """Ratio-of-rate-ratios: pandemic RR vs pre-pandemic RR within each zone."""

    rows = []
    for outcome in zone_rr["outcome"].unique():
        sub = zone_rr[zone_rr["outcome"] == outcome]
        pre_label = next(p for p in PERIODS[outcome] if p.startswith("Pre"))
        pan_label = next(p for p in PERIODS[outcome] if p.startswith("Pandemic"))
        post_label = next(p for p in PERIODS[outcome] if p.startswith("Post"))
        for zone in ["Below empirical p10", "Above empirical p90"]:
            pre_rows = sub[(sub["period"] == pre_label) & (sub["growth_zone"] == zone)]
            for comp_label in (pan_label, post_label):
                comp_rows = sub[(sub["period"] == comp_label) & (sub["growth_zone"] == zone)]
                if pre_rows.empty or comp_rows.empty:
                    continue
                pre = pre_rows.iloc[0]
                comp = comp_rows.iloc[0]
                log_ror = comp["log_rr"] - pre["log_rr"]
                se = float(np.sqrt(comp["log_rr_se"] ** 2 + pre["log_rr_se"] ** 2))
                z = log_ror / se if se > 0 else np.nan
                rows.append(
                    {
                        "outcome": outcome,
                        "growth_zone": zone,
                        "comparison": f"{comp_label} vs {pre_label}",
                        "ror": float(np.exp(log_ror)),
                        "ror_95ci_lower": float(np.exp(log_ror - 1.96 * se)),
                        "ror_95ci_upper": float(np.exp(log_ror + 1.96 * se)),
                        "z_statistic": float(z),
                        "p_value": float(2 * stats.norm.sf(abs(z))) if se > 0 else np.nan,
                    }
                )
    return pd.DataFrame(rows)


def transportability_auc() -> pd.DataFrame:
    """Fit GA+log residual on pre-pandemic; measure weighted AUC within each period."""

    rows = []
    for outcome, (deaths_col, denom_col) in OUTCOME_SPECS.items():
        surface = _surface(outcome)
        frame = filtered_model_frame(surface, deaths_col, denom_col)
        pre_label = next(p for p in PERIODS[outcome] if p.startswith("Pre"))
        pre_years = PERIODS[outcome][pre_label]
        train = frame[frame["year"].isin(pre_years)].copy()
        fit, x = fit_grouped_binomial(train, denom_col, "residual")
        for period, years in PERIODS[outcome].items():
            sub = frame[frame["year"].isin(years)].copy()
            if sub.empty:
                continue
            preds = predict_on(fit, x.columns, sub, "residual")
            auc = weighted_auc_from_cells(
                sub["death_rate"].to_numpy(float), sub[denom_col].to_numpy(float), preds
            )
            rows.append(
                {
                    "outcome": outcome,
                    "period": period,
                    "model": "GA + log residual (trained pre-pandemic)",
                    "weighted_auc": float(auc),
                    "n_cells": int(len(sub)),
                    "total_deaths": float((sub["death_rate"] * sub[denom_col]).sum()),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    log_block("Period-specific growth-zone rate ratios")
    zone_rr = period_zone_rate_ratios()
    print(zone_rr.to_string(index=False))
    write_table(
        zone_rr,
        "expanded_table_covid_period_zone_rate_ratios",
        "Period-specific growth-zone perinatal mortality rate ratios (versus the "
        "empirical p10-p90 zone) for pre-pandemic, pandemic, and post-pandemic periods, "
        "with delta-method 95% confidence intervals.",
        "tab:covid_period_zone_rate_ratios",
        float_format="%.4f",
        also_app_data="covid_period_zone_rate_ratios.csv",
    )

    log_block("Pandemic shift tests (ratio-of-rate-ratios)")
    shifts = shift_tests(zone_rr)
    print(shifts.to_string(index=False))
    write_table(
        shifts,
        "expanded_table_covid_shift_tests",
        "Ratio-of-rate-ratios shift tests comparing pandemic and post-pandemic "
        "growth-zone rate ratios to the pre-pandemic baseline. A ratio near 1 with a "
        "confidence interval spanning 1 indicates the growth-mortality relationship was "
        "stable through the pandemic shock.",
        "tab:covid_shift_tests",
        float_format="%.4f",
        also_app_data="covid_shift_tests.csv",
    )

    log_block("Transportability of the pre-pandemic growth model")
    transport = transportability_auc()
    print(transport.to_string(index=False))
    write_table(
        transport,
        "expanded_table_covid_transportability_auc",
        "Weighted AUC of a GA + log-residual grouped-binomial model trained on the "
        "pre-pandemic period and evaluated within each period, testing whether the "
        "pre-pandemic growth-mortality model continued to discriminate risk.",
        "tab:covid_transportability_auc",
        float_format="%.4f",
        also_app_data="covid_transportability_auc.csv",
    )

    def _ror(outcome: str, zone: str, kind: str) -> float:
        sub = shifts[
            (shifts["outcome"] == outcome)
            & (shifts["growth_zone"] == zone)
            & (shifts["comparison"].str.startswith("Pandemic"))
        ]
        return float(sub[kind].iloc[0]) if not sub.empty else float("nan")

    metrics = {
        "covid_infant_below_p10_pandemic_ror": _ror("Cohort infant death", "Below empirical p10", "ror"),
        "covid_infant_below_p10_pandemic_ror_p": _ror("Cohort infant death", "Below empirical p10", "p_value"),
        "covid_fetal_below_p10_pandemic_ror": _ror("Fetal death", "Below empirical p10", "ror"),
        "covid_fetal_below_p10_pandemic_ror_p": _ror("Fetal death", "Below empirical p10", "p_value"),
        "covid_fetal_above_p90_pandemic_ror": _ror("Fetal death", "Above empirical p90", "ror"),
    }
    for outcome in OUTCOME_SPECS:
        for period in PERIODS[outcome]:
            sub = transport[(transport["outcome"] == outcome) & (transport["period"] == period)]
            if not sub.empty:
                tag = period.split(" ")[0].lower().replace("-", "")
                key = f"covid_{'infant' if 'infant' in outcome else 'fetal'}_auc_{tag}"
                metrics[key] = float(sub["weighted_auc"].iloc[0])
    update_metrics(metrics)
    print("\nCOVID natural-experiment metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main()
