#!/usr/bin/env python3
"""Fetuses-at-risk (FAR) reformulation of fetal mortality (Iteration 1).

The primary manuscript fetal surface uses a delivery-based denominator
(fetal deaths / [fetal deaths + matched live births] within a cell). A stated
limitation is that this is not a prospective fetuses-at-risk hazard. This module
adds the FAR formulation of Yudkin/Joseph: the denominator at completed week t
is the number of fetuses still in utero at the start of week t, approximated by
all deliveries (live births + fetal deaths) occurring at week t or later.

It then asks the scientifically important question: does the growth-zone
stillbirth signal (below-p10, above-p90) strengthen, attenuate, or persist when
the denominator is switched from delivery-based to prospective fetuses-at-risk?
Persistence under both denominators is a robustness contribution; divergence is
itself a finding about denominator dependence.

Inputs are the deterministic processed fetal surface. No new outcome data.
"""

from __future__ import annotations

import os
from pathlib import Path as _Path

os.environ.setdefault("MPLCONFIGDIR", str(_Path(__file__).resolve().parents[1] / "outputs" / ".mplcache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from extended_analysis_common import (
    APP_ASSETS,
    FIGURES,
    MANUSCRIPT_FIGURES,
    load_fetal_surface,
    log_block,
    update_metrics,
    write_table,
)


GA_MIN, GA_MAX = 24, 42
REF_ZONE = "Empirical p10-p90"


def _weekly(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse to completed-week deliveries and fetal deaths."""

    tmp = df[df["ga_week"].between(GA_MIN, GA_MAX)].copy()
    weekly = tmp.groupby("ga_week", observed=True).agg(
        live_births=("natality_births", "sum"),
        fetal_deaths=("fetal_deaths", "sum"),
    )
    weekly["deliveries"] = weekly["live_births"] + weekly["fetal_deaths"]
    return weekly.sort_index()


def _far_denominator(weekly: pd.DataFrame) -> pd.Series:
    """Fetuses at risk at the start of week t = deliveries at week >= t."""

    deliveries = weekly["deliveries"]
    # Reverse cumulative sum: fetuses in utero at start of week t.
    far = deliveries[::-1].cumsum()[::-1]
    return far


def overall_hazards() -> pd.DataFrame:
    weekly = _weekly(load_fetal_surface())
    far = _far_denominator(weekly)
    out = pd.DataFrame(
        {
            "ga_week": weekly.index.astype(int),
            "fetal_deaths": weekly["fetal_deaths"].to_numpy(float),
            "deliveries_in_week": weekly["deliveries"].to_numpy(float),
            "fetuses_at_risk_start_of_week": far.to_numpy(float),
        }
    )
    out["delivery_based_rate_per_1000"] = out["fetal_deaths"] / out["deliveries_in_week"] * 1000
    out["far_hazard_per_1000"] = out["fetal_deaths"] / out["fetuses_at_risk_start_of_week"] * 1000
    return out


def zone_far_summary() -> pd.DataFrame:
    surface = load_fetal_surface()
    surface = surface[surface["ga_week"].between(GA_MIN, GA_MAX)].copy()
    rows = []
    # Reference cumulative FAR hazard for ratio computation.
    ref_cum = None
    ref_delivery_rate = None
    cache = {}
    for zone, zdf in surface.groupby("growth_zone", observed=True):
        weekly = zdf.groupby("ga_week", observed=True).agg(
            live_births=("natality_births", "sum"),
            fetal_deaths=("fetal_deaths", "sum"),
        )
        weekly["deliveries"] = weekly["live_births"] + weekly["fetal_deaths"]
        weekly = weekly.sort_index()
        far = weekly["deliveries"][::-1].cumsum()[::-1]
        far_hazard = (weekly["fetal_deaths"] / far).replace([np.inf, -np.inf], np.nan)
        # Cumulative prospective stillbirth risk across the window (sum of weekly hazards).
        cumulative_far = float(np.nansum(far_hazard) * 1000)
        total_fd = float(weekly["fetal_deaths"].sum())
        total_deliveries = float(weekly["deliveries"].sum())
        delivery_rate = total_fd / total_deliveries * 1000 if total_deliveries else np.nan
        cache[zone] = (cumulative_far, delivery_rate)

    ref_cum, ref_delivery_rate = cache.get(REF_ZONE, (np.nan, np.nan))
    for zone, (cumulative_far, delivery_rate) in cache.items():
        rows.append(
            {
                "growth_zone": zone,
                "cumulative_far_stillbirth_per_1000": cumulative_far,
                "delivery_based_rate_per_1000": delivery_rate,
                "far_hazard_ratio_vs_reference": cumulative_far / ref_cum if ref_cum else np.nan,
                "delivery_based_ratio_vs_reference": delivery_rate / ref_delivery_rate
                if ref_delivery_rate
                else np.nan,
            }
        )
    order = {"Below empirical p10": 0, "Empirical p10-p90": 1, "Above empirical p90": 2}
    out = pd.DataFrame(rows)
    out["__o"] = out["growth_zone"].map(order).fillna(9)
    return out.sort_values("__o").drop(columns="__o").reset_index(drop=True)


def make_figure(overall: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    ax.plot(
        overall["ga_week"],
        overall["delivery_based_rate_per_1000"],
        marker="o",
        label="Delivery-based rate (per 1,000 deliveries)",
        color="#9a4b1f",
    )
    ax.plot(
        overall["ga_week"],
        overall["far_hazard_per_1000"],
        marker="s",
        label="Fetuses-at-risk hazard (per 1,000 in utero)",
        color="#0b5f8a",
    )
    ax.set_yscale("log")
    ax.set_xlabel("Completed gestational week")
    ax.set_ylabel("Stillbirth rate / hazard per 1,000 (log scale)")
    ax.set_title("Delivery-based vs fetuses-at-risk stillbirth, 2016-2024")
    ax.legend()
    fig.tight_layout()
    for path in [
        FIGURES / "expanded_fig_fetuses_at_risk.png",
        MANUSCRIPT_FIGURES / "fig8_fetuses_at_risk.png",
        APP_ASSETS / "fetuses_at_risk.png",
    ]:
        fig.savefig(path, dpi=200)
    plt.close(fig)


def main() -> None:
    log_block("Fetuses-at-risk overall hazards by gestational week")
    overall = overall_hazards()
    print(overall.to_string(index=False))
    write_table(
        overall,
        "expanded_table_fetuses_at_risk_hazards",
        "Delivery-based stillbirth rate versus prospective fetuses-at-risk stillbirth hazard "
        "by completed gestational week, 2016-2024. The fetuses-at-risk denominator at week t "
        "is the number of fetuses still in utero at the start of week t (deliveries at week t "
        "or later).",
        "tab:fetuses_at_risk_hazards",
        float_format="%.4f",
        also_app_data="fetuses_at_risk_hazards.csv",
    )

    log_block("Fetuses-at-risk growth-zone summary")
    zone = zone_far_summary()
    print(zone.to_string(index=False))
    write_table(
        zone,
        "expanded_table_far_zone_summary",
        "Growth-zone stillbirth signal under delivery-based versus prospective fetuses-at-risk "
        "denominators. Persistence of the below-p10 and above-p90 ratios under both frameworks "
        "indicates the growth-zone signal is not an artifact of the delivery-based denominator.",
        "tab:far_zone_summary",
        float_format="%.4f",
        also_app_data="far_zone_summary.csv",
    )

    make_figure(overall)

    def _zone(z: str, col: str) -> float:
        m = zone[zone["growth_zone"] == z]
        return float(m.iloc[0][col]) if not m.empty else float("nan")

    update_metrics(
        {
            "far_below_p10_hazard_ratio": _zone("Below empirical p10", "far_hazard_ratio_vs_reference"),
            "far_below_p10_delivery_ratio": _zone("Below empirical p10", "delivery_based_ratio_vs_reference"),
            "far_above_p90_hazard_ratio": _zone("Above empirical p90", "far_hazard_ratio_vs_reference"),
            "far_above_p90_delivery_ratio": _zone("Above empirical p90", "delivery_based_ratio_vs_reference"),
            "far_term_hazard_per_1000": float(
                overall.loc[overall["ga_week"] == 40, "far_hazard_per_1000"].iloc[0]
            )
            if (overall["ga_week"] == 40).any()
            else float("nan"),
        }
    )
    print("\nFAR metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main()
