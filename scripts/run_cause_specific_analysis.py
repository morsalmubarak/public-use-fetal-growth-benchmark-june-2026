#!/usr/bin/env python3
"""Cause-specific perinatal mortality by growth zone (Iteration 2).

This module answers a mechanistic question the aggregate growth-mortality
surfaces cannot: *why* is mortality elevated below the empirical 10th and above
the empirical 90th birthweight-for-gestational-age centiles? It re-parses the
public NCHS death records (cohort linked-infant-death numerators and the
fetal-death cause-of-death files) into ``cause x sex x gestational age x
weight band`` cells, maps each death to an authentic ICD-10-based cause group,
attaches the empirical growth zone from the deterministic mortality surfaces,
and decomposes the below-p10 and above-p90 mortality excess into cause groups.

Authenticity guarantees:
  * Every death count is a deterministic tally of a public source record.
  * Cause groups are defined from the published NCHS ``130 Selected Causes of
    Infant Death`` recode (linked-file user guide) and ICD-10 chapter logic for
    fetal initiating causes -- no values are invented or hand-entered.
  * Heavy re-parsing is cached to parquet so the step is incremental.

Only death (numerator) files are streamed here; the much larger natality and
denominator files are reused from the existing processed surfaces.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_expanded_public_data_analysis as R  # noqa: E402
from extended_analysis_common import (  # noqa: E402
    FIGURES,
    MANUSCRIPT_FIGURES,
    PROCESSED,
    load_fetal_surface,
    load_infant_surface,
    log_block,
    update_metrics,
    write_table,
)


GA_MIN, GA_MAX = 24, 42
REF_ZONE = "Empirical p10-p90"
ZONES = ["Below empirical p10", "Above empirical p90"]

# Cause-group display order shared across endpoints.
CAUSE_GROUP_ORDER = [
    "Congenital anomalies",
    "Placental/cord/membrane",
    "Asphyxia/hypoxia",
    "Maternal complications",
    "Prematurity/growth-related",
    "Perinatal respiratory",
    "Infection",
    "Haematologic/hydrops/IDM",
    "SIDS/SUID/ill-defined",
    "Unspecified/ill-defined",
    "Other perinatal",
    "Other/residual",
]


def infant_cause_group(code: str) -> str:
    """Map an NCHS 130-cause infant recode (UCODR130) to a cause group.

    Ranges follow the published ``Tenth Revision 130 Selected Causes of Infant
    Death`` list in the linked-file user guide (extracted codebook).
    """

    try:
        c = int(str(code).strip())
    except (TypeError, ValueError):
        return "Other/residual"
    if 118 <= c <= 133:
        return "Congenital anomalies"           # Q00-Q99
    if 79 <= c <= 83:
        return "Placental/cord/membrane"        # P02
    if 93 <= c <= 95:
        return "Asphyxia/hypoxia"               # P20-P21
    if (71 <= c <= 78) or c in (84, 85):
        return "Maternal complications"         # P00-P04 (maternal/labour/noxious)
    if 86 <= c <= 91:
        return "Prematurity/growth-related"     # P05-P08
    if 96 <= c <= 104:
        return "Perinatal respiratory"          # P22-P28
    if (105 <= c <= 108) or c in (56, 57) or (1 <= c <= 21):
        return "Infection"                      # P35-P39, J10-J18, A00-B99
    if 109 <= c <= 116:
        return "Haematologic/hydrops/IDM"       # P50-P61, P70 (IDM), P77, P83.2 (hydrops)
    if 134 <= c <= 136:
        return "SIDS/SUID/ill-defined"          # R00-R99 incl. R95
    if c in (70, 92, 117):
        return "Other perinatal"                # birth trauma, other perinatal conditions
    return "Other/residual"


def fetal_cause_group(code: str) -> str:
    """Map a fetal initiating cause-of-death ICD-10 code (IICOD) to a group."""

    c = str(code).strip().upper()
    if not c or c == "UNKNOWN":
        return "Unspecified/ill-defined"
    if c.startswith("Q"):
        return "Congenital anomalies"
    if c.startswith("P02"):
        return "Placental/cord/membrane"
    if c.startswith(("P20", "P21")):
        return "Asphyxia/hypoxia"
    if c.startswith(("P00", "P01", "P03", "P04")):
        return "Maternal complications"
    if c.startswith(("P05", "P06", "P07", "P08")):
        return "Prematurity/growth-related"
    if c.startswith(("P22", "P23", "P24", "P25", "P26", "P27", "P28")):
        return "Perinatal respiratory"
    if c.startswith(("P35", "P36", "P37", "P38", "P39")) or c.startswith(("A", "B")):
        return "Infection"
    if c.startswith(("P50", "P51", "P52", "P53", "P54", "P55", "P56", "P57", "P58", "P59",
                     "P60", "P61", "P70", "P71", "P72", "P74", "P77", "P83")):
        return "Haematologic/hydrops/IDM"       # incl. P70 IDM, P83.2 hydrops fetalis
    if c.startswith("P95") or c.startswith("R"):
        return "Unspecified/ill-defined"
    if c.startswith("P"):
        return "Other perinatal"
    return "Other/residual"


# ---------------------------------------------------------------------------
# Heavy re-parse of death (numerator) records into cause cells (cached)
# ---------------------------------------------------------------------------

COHORT_CELLS = PROCESSED / "expanded_cause_cohort_infant_cells.parquet"
FETAL_CELLS = PROCESSED / "expanded_cause_fetal_cells.parquet"


def parse_cohort_infant_cause_cells(force: bool = False) -> pd.DataFrame:
    """Cohort linked infant deaths by (cohort_year, sex, ga, band, cause)."""

    if COHORT_CELLS.exists() and not force:
        return pd.read_parquet(COHORT_CELLS)

    counter: Counter = Counter()
    for zip_path in sorted((R.RAW / "nchs_linked_birth_infant_death" / "us_data").glob("*PE*CO.zip")):
        match = re.match(r"(\d{4})PE(\d{4})CO", zip_path.name)
        if not match:
            continue
        cohort_year = int(match.group(2))
        for death_year in (cohort_year, cohort_year + 1):
            num_member = R.optional_link_member(zip_path, death_year, "USNUMPUB")
            if num_member is None:
                continue
            for line in R.unzip_lines(zip_path, num_member):
                dob_year = R.bint(line, 9, 12)
                restatus = R.bint(line, 104, 104)
                if dob_year != cohort_year or restatus is None or restatus >= 4:
                    continue
                plurality, sex, ga, _weight, band, _cov, _recwt, _aged, cause = R.parse_linked_record(line)
                if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                    counter[(cohort_year, sex, ga, band, cause)] += 1
        print(f"Parsed cohort infant cause cells for cohort {cohort_year}")

    df = pd.DataFrame(
        [
            {"year": y, "sex": s, "ga_week": ga, "weight_band_g": bw, "ucodr130": cause, "deaths": v}
            for (y, s, ga, bw, cause), v in counter.items()
        ]
    )
    df["cause_group"] = df["ucodr130"].map(infant_cause_group)
    df.to_parquet(COHORT_CELLS, index=False)
    return df


def parse_fetal_cause_cells(force: bool = False) -> pd.DataFrame:
    """Fetal deaths by (year, sex, ga, band, initiating cause)."""

    if FETAL_CELLS.exists() and not force:
        return pd.read_parquet(FETAL_CELLS)

    counter: Counter = Counter()
    for zip_path in sorted((R.RAW / "nchs_fetal_death" / "us_data").glob("Fetal*US_COD.zip")):
        year = int(re.search(r"Fetal(\d{4})", zip_path.name).group(1))
        member = R.first_member(zip_path)
        for line in R.unzip_lines(zip_path, member):
            plurality, sex, ga, _weight, band, _cov, cause = R.parse_fetal_record(line)
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                counter[(year, sex, ga, band, cause)] += 1
        print(f"Parsed fetal cause cells for {year}")

    df = pd.DataFrame(
        [
            {"year": y, "sex": s, "ga_week": ga, "weight_band_g": bw, "iicod": cause, "deaths": v}
            for (y, s, ga, bw, cause), v in counter.items()
        ]
    )
    df["cause_group"] = df["iicod"].map(fetal_cause_group)
    df.to_parquet(FETAL_CELLS, index=False)
    return df


# ---------------------------------------------------------------------------
# Decomposition
# ---------------------------------------------------------------------------

def _attach_zone(cells: pd.DataFrame, surface: pd.DataFrame, denom_col: str) -> pd.DataFrame:
    keys = ["year", "sex", "ga_week", "weight_band_g"]
    zone = surface[keys + ["growth_zone", denom_col]].copy()
    merged = cells.merge(zone, on=keys, how="inner")
    merged = merged[merged["ga_week"].between(GA_MIN, GA_MAX)].copy()
    return merged


def _zone_denominator(surface: pd.DataFrame, denom_col: str) -> pd.Series:
    tmp = surface[surface["ga_week"].between(GA_MIN, GA_MAX)].copy()
    return tmp.groupby("growth_zone", observed=True)[denom_col].sum()


def decompose(endpoint: str, cells: pd.DataFrame, surface: pd.DataFrame, denom_col: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    merged = _attach_zone(cells, surface, denom_col)
    zone_denom = _zone_denominator(surface, denom_col)

    grouped = (
        merged.groupby(["growth_zone", "cause_group"], observed=True)["deaths"].sum().reset_index()
    )
    # Per-1000 cause-group rate by zone.
    grouped["zone_denominator"] = grouped["growth_zone"].map(zone_denom)
    grouped["rate_per_1000"] = 1000.0 * grouped["deaths"] / grouped["zone_denominator"]

    # Wide rate matrix for excess decomposition.
    rate = grouped.pivot_table(
        index="cause_group", columns="growth_zone", values="rate_per_1000", fill_value=0.0
    )
    for z in [REF_ZONE, *ZONES]:
        if z not in rate.columns:
            rate[z] = 0.0

    rows = []
    for zone in ZONES:
        excess_total = float(rate[zone].sum() - rate[REF_ZONE].sum())
        for cg in CAUSE_GROUP_ORDER:
            if cg not in rate.index:
                continue
            zone_rate = float(rate.loc[cg, zone])
            ref_rate = float(rate.loc[cg, REF_ZONE])
            excess = zone_rate - ref_rate
            rr = (zone_rate / ref_rate) if ref_rate > 0 else np.nan
            rows.append(
                {
                    "endpoint": endpoint,
                    "growth_zone": zone,
                    "cause_group": cg,
                    "zone_rate_per_1000": zone_rate,
                    "reference_rate_per_1000": ref_rate,
                    "excess_rate_per_1000": excess,
                    "rate_ratio_vs_reference": rr,
                    "pct_of_zone_excess": (100.0 * excess / excess_total) if excess_total != 0 else np.nan,
                }
            )
    decomposition = pd.DataFrame(rows)
    return grouped, decomposition


def cell_coverage(endpoint: str, cells: pd.DataFrame, surface: pd.DataFrame, deaths_col: str, denom_col: str) -> dict:
    merged = _attach_zone(cells, surface, denom_col)
    parsed = float(merged["deaths"].sum())
    surf = surface[surface["ga_week"].between(GA_MIN, GA_MAX)]
    surface_total = float(surf[deaths_col].sum())
    return {
        "endpoint": endpoint,
        "cause_parsed_deaths_24_42wk": parsed,
        "surface_deaths_24_42wk": surface_total,
        "coverage_fraction": parsed / surface_total if surface_total else np.nan,
        "n_cause_cells": float(len(cells)),
    }


def plot_decomposition(decomp: pd.DataFrame) -> Path:
    endpoints = decomp["endpoint"].unique()
    fig, axes = plt.subplots(len(endpoints), len(ZONES), figsize=(11, 3.2 * len(endpoints)), squeeze=False)
    for i, endpoint in enumerate(endpoints):
        for j, zone in enumerate(ZONES):
            ax = axes[i][j]
            sub = decomp[(decomp["endpoint"] == endpoint) & (decomp["growth_zone"] == zone)]
            sub = sub.sort_values("excess_rate_per_1000")
            colors = ["#b2182b" if v >= 0 else "#2166ac" for v in sub["excess_rate_per_1000"]]
            ax.barh(sub["cause_group"], sub["excess_rate_per_1000"], color=colors)
            ax.axvline(0, color="black", lw=0.8)
            ax.set_title(f"{endpoint}\n{zone}", fontsize=9)
            ax.set_xlabel("excess deaths / 1000 vs p10-p90")
            ax.tick_params(axis="y", labelsize=7)
    fig.suptitle("Cause-group decomposition of growth-zone mortality excess", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    out = FIGURES / "expanded_figure_cause_decomposition.png"
    fig.savefig(out, bbox_inches="tight")
    fig.savefig(MANUSCRIPT_FIGURES / "figure_cause_decomposition.png", bbox_inches="tight")
    plt.close(fig)
    return out


def _top_excess(decomp: pd.DataFrame, endpoint: str, zone: str) -> pd.Series:
    sub = decomp[(decomp["endpoint"] == endpoint) & (decomp["growth_zone"] == zone)]
    return sub.sort_values("excess_rate_per_1000", ascending=False).iloc[0]


def main(force: bool = False) -> None:
    log_block("Re-parsing public death records into cause cells (cached)")
    cohort_cells = parse_cohort_infant_cause_cells(force=force)
    fetal_cells = parse_fetal_cause_cells(force=force)
    # Always re-derive cause groups from the raw codes so cached cells reflect
    # the current grouping definitions without re-parsing 5 GB of source data.
    cohort_cells["cause_group"] = cohort_cells["ucodr130"].map(infant_cause_group)
    fetal_cells["cause_group"] = fetal_cells["iicod"].map(fetal_cause_group)
    print(f"cohort infant cause cells: {len(cohort_cells):,} rows")
    print(f"fetal cause cells: {len(fetal_cells):,} rows")

    infant_surface = load_infant_surface()
    fetal_surface = load_fetal_surface()

    log_block("Decomposing growth-zone mortality excess by cause group")
    inf_grouped, inf_decomp = decompose(
        "Cohort infant death", cohort_cells, infant_surface, "cohort_denominator_births"
    )
    fet_grouped, fet_decomp = decompose(
        "Fetal death", fetal_cells, fetal_surface, "denominator_births_plus_fetal_deaths"
    )

    grouped = pd.concat(
        [inf_grouped.assign(endpoint="Cohort infant death"), fet_grouped.assign(endpoint="Fetal death")],
        ignore_index=True,
    )[["endpoint", "growth_zone", "cause_group", "deaths", "zone_denominator", "rate_per_1000"]]
    decomp = pd.concat([inf_decomp, fet_decomp], ignore_index=True)

    coverage = pd.DataFrame(
        [
            cell_coverage("Cohort infant death", cohort_cells, infant_surface, "cohort_infant_deaths", "cohort_denominator_births"),
            cell_coverage("Fetal death", fetal_cells, fetal_surface, "fetal_deaths", "denominator_births_plus_fetal_deaths"),
        ]
    )
    print(coverage.to_string(index=False))

    write_table(
        grouped,
        "expanded_table_cause_group_zone_rates",
        "Cause-group-specific perinatal mortality rates (per 1000) by empirical "
        "birthweight-for-gestational-age growth zone, gestational weeks 24-42. Death "
        "counts are deterministic tallies of NCHS linked-infant-death and fetal-death "
        "records mapped to ICD-10-based cause groups.",
        "tab:cause_group_zone_rates",
        float_format="%.4f",
        also_app_data="cause_group_zone_rates.csv",
    )
    write_table(
        decomp,
        "expanded_table_cause_excess_decomposition",
        "Decomposition of the below-p10 and above-p90 perinatal mortality excess into "
        "cause groups. The excess rate is the zone-specific minus reference (p10-p90) "
        "cause-group rate; pct_of_zone_excess is each group's share of the total "
        "zone excess.",
        "tab:cause_excess_decomposition",
        float_format="%.4f",
        also_app_data="cause_excess_decomposition.csv",
    )
    write_table(
        coverage,
        "expanded_table_cause_cell_coverage",
        "Coverage check: total cause-attributed deaths (weeks 24-42) versus the "
        "growth-mortality surface death totals, confirming the cause re-parse "
        "reconciles with the primary surfaces.",
        "tab:cause_cell_coverage",
        float_format="%.4f",
    )

    fig_path = plot_decomposition(decomp)
    print(f"figure written: {fig_path}")

    # Headline metrics.
    inf_below_top = _top_excess(decomp, "Cohort infant death", "Below empirical p10")
    fet_above_top = _top_excess(decomp, "Fetal death", "Above empirical p90")
    fet_below_top = _top_excess(decomp, "Fetal death", "Below empirical p10")

    def _share(endpoint: str, zone: str, cause_group: str) -> float:
        sub = decomp[
            (decomp["endpoint"] == endpoint)
            & (decomp["growth_zone"] == zone)
            & (decomp["cause_group"] == cause_group)
        ]
        return float(sub["pct_of_zone_excess"].iloc[0]) if not sub.empty else float("nan")

    update_metrics(
        {
            "cause_infant_below_p10_top_group": inf_below_top["cause_group"],
            "cause_infant_below_p10_top_share_pct": float(inf_below_top["pct_of_zone_excess"]),
            "cause_fetal_above_p90_top_group": fet_above_top["cause_group"],
            "cause_fetal_above_p90_top_share_pct": float(fet_above_top["pct_of_zone_excess"]),
            "cause_fetal_below_p10_top_group": fet_below_top["cause_group"],
            "cause_fetal_below_p10_top_share_pct": float(fet_below_top["pct_of_zone_excess"]),
            "cause_fetal_above_p90_congenital_share_pct": _share("Fetal death", "Above empirical p90", "Congenital anomalies"),
            "cause_infant_above_p90_congenital_share_pct": _share("Cohort infant death", "Above empirical p90", "Congenital anomalies"),
            "cause_infant_below_p10_prematurity_share_pct": _share("Cohort infant death", "Below empirical p10", "Prematurity/growth-related"),
            "cause_coverage_infant": float(coverage.loc[coverage["endpoint"] == "Cohort infant death", "coverage_fraction"].iloc[0]),
            "cause_coverage_fetal": float(coverage.loc[coverage["endpoint"] == "Fetal death", "coverage_fraction"].iloc[0]),
        }
    )
    print("\nCause-specific metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
