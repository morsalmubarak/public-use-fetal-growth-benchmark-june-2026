#!/usr/bin/env python3
"""Kitagawa decomposition of the Black-White perinatal mortality gap (Iteration 2).

The non-Hispanic Black versus non-Hispanic White perinatal mortality gap is
decomposed into two additive components using the symmetric Kitagawa formula:

  * a *growth-distribution* component -- the share of the gap explained by Black
    and White infants being differently distributed across the empirical
    birthweight-for-gestational-age growth zones (below p10 / p10-p90 / above
    p90); and
  * a *zone-specific-risk* component -- the share explained by differences in
    mortality *within* the same growth zone.

This separates "are Black infants more often growth-restricted?" from "do Black
infants die more even at the same growth status?", which carries direct policy
meaning.

Authenticity: race-stratified birth and death counts are deterministic tallies
of public NCHS records. The heavy denominator re-parse (cohort linked
denominator and natality files) is cached to parquet for incremental reuse.
Each record's growth zone is assigned from the deterministic mortality-surface
zone lookup, which is a fixed function of (sex, gestational week, weight band).
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_expanded_public_data_analysis as R  # noqa: E402
from extended_analysis_common import (  # noqa: E402
    PROCESSED,
    load_fetal_surface,
    load_infant_surface,
    log_block,
    update_metrics,
    write_table,
)


GA_MIN, GA_MAX = 24, 42
RACES = ["NH White", "NH Black"]
ZONE_ORDER = ["Below empirical p10", "Empirical p10-p90", "Above empirical p90"]

RACE_CELLS = {
    "cohort_denominator": PROCESSED / "expanded_race_cohort_denominator_cells.parquet",
    "cohort_deaths": PROCESSED / "expanded_race_cohort_infant_death_cells.parquet",
    "natality": PROCESSED / "expanded_race_natality_cells.parquet",
    "fetal_deaths": PROCESSED / "expanded_race_fetal_death_cells.parquet",
}


def _counter_to_df(counter: Counter, value_col: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"year": y, "race_hisp": r, "sex": s, "ga_week": ga, "weight_band_g": bw, value_col: v}
            for (y, r, s, ga, bw), v in counter.items()
        ]
    )


def parse_race_cells(force: bool = False) -> dict[str, pd.DataFrame]:
    if not force and all(p.exists() for p in RACE_CELLS.values()):
        return {k: pd.read_parquet(p) for k, p in RACE_CELLS.items()}

    den_core: Counter = Counter()
    death_core: Counter = Counter()
    nat_core: Counter = Counter()
    fetal_core: Counter = Counter()

    # Cohort linked denominator + numerator (births and deaths by race x cell).
    for zip_path in sorted((R.RAW / "nchs_linked_birth_infant_death" / "us_data").glob("*PE*CO.zip")):
        match = re.match(r"(\d{4})PE(\d{4})CO", zip_path.name)
        if not match:
            continue
        cohort_year = int(match.group(2))
        den_member = R.optional_link_member(zip_path, cohort_year, "USDENPUB")
        if den_member is not None:
            for line in R.unzip_lines(zip_path, den_member):
                restatus = R.bint(line, 104, 104)
                if restatus is None or restatus >= 4:
                    continue
                plurality, sex, ga, _w, band, cov = R.parse_linked_birth_record(line)
                if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                    den_core[(cohort_year, cov["race_hisp"], sex, ga, band)] += 1
        for death_year in (cohort_year, cohort_year + 1):
            num_member = R.optional_link_member(zip_path, death_year, "USNUMPUB")
            if num_member is None:
                continue
            for line in R.unzip_lines(zip_path, num_member):
                dob_year = R.bint(line, 9, 12)
                restatus = R.bint(line, 104, 104)
                if dob_year != cohort_year or restatus is None or restatus >= 4:
                    continue
                plurality, sex, ga, _w, band, cov, _rw, _ad, _c = R.parse_linked_record(line)
                if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                    death_core[(cohort_year, cov["race_hisp"], sex, ga, band)] += 1
        print(f"Parsed race cohort cells {cohort_year}")

    # Natality (fetal-period denominator births by race x cell).
    for zip_path in sorted((R.RAW / "nchs_natality" / "us_data").glob("Nat*us.zip")):
        year = int(re.search(r"Nat(\d{4})", zip_path.name).group(1))
        member = R.first_member(zip_path)
        for line in R.unzip_lines(zip_path, member):
            plurality, sex, ga, _w, band, cov = R.parse_natality_record(line)
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                nat_core[(year, cov["race_hisp"], sex, ga, band)] += 1
        print(f"Parsed race natality cells {year}")

    # Fetal deaths by race x cell.
    for zip_path in sorted((R.RAW / "nchs_fetal_death" / "us_data").glob("Fetal*US_COD.zip")):
        year = int(re.search(r"Fetal(\d{4})", zip_path.name).group(1))
        member = R.first_member(zip_path)
        for line in R.unzip_lines(zip_path, member):
            plurality, sex, ga, _w, band, cov, _c = R.parse_fetal_record(line)
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                fetal_core[(year, cov["race_hisp"], sex, ga, band)] += 1
        print(f"Parsed race fetal cells {year}")

    frames = {
        "cohort_denominator": _counter_to_df(den_core, "births"),
        "cohort_deaths": _counter_to_df(death_core, "deaths"),
        "natality": _counter_to_df(nat_core, "births"),
        "fetal_deaths": _counter_to_df(fetal_core, "deaths"),
    }
    for key, frame in frames.items():
        frame.to_parquet(RACE_CELLS[key], index=False)
    return frames


def _zone_lookup(surface: pd.DataFrame) -> pd.DataFrame:
    return (
        surface[["sex", "ga_week", "weight_band_g", "growth_zone"]]
        .drop_duplicates()
        .reset_index(drop=True)
    )


def _race_zone_table(cells: pd.DataFrame, zone_lu: pd.DataFrame, value_col: str) -> pd.DataFrame:
    tmp = cells[cells["race_hisp"].isin(RACES) & cells["ga_week"].between(GA_MIN, GA_MAX)].copy()
    tmp = tmp.merge(zone_lu, on=["sex", "ga_week", "weight_band_g"], how="inner")
    return tmp.groupby(["race_hisp", "growth_zone"], observed=True)[value_col].sum().reset_index()


def kitagawa(births: pd.DataFrame, deaths: pd.DataFrame, endpoint: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Symmetric Kitagawa decomposition by growth zone.

    births/deaths: race_hisp x growth_zone aggregated counts.
    """

    b = births.pivot_table(index="growth_zone", columns="race_hisp", values="births", fill_value=0.0)
    d = deaths.pivot_table(index="growth_zone", columns="race_hisp", values="deaths", fill_value=0.0)
    for frame in (b, d):
        for z in ZONE_ORDER:
            if z not in frame.index:
                frame.loc[z] = 0.0
    b = b.reindex(ZONE_ORDER)
    d = d.reindex(ZONE_ORDER)

    totals = {r: float(b[r].sum()) for r in RACES}
    # Zone share p_{g,z} and zone-specific rate r_{g,z} (per 1000).
    p = {r: (b[r] / totals[r]) for r in RACES}
    rate = {r: (1000.0 * d[r] / b[r].replace(0, np.nan)).fillna(0.0) for r in RACES}

    overall = {r: float((p[r] * rate[r]).sum()) for r in RACES}
    gap = overall["NH Black"] - overall["NH White"]

    dist_component = ((p["NH Black"] - p["NH White"]) * (rate["NH Black"] + rate["NH White"]) / 2.0)
    rate_component = ((rate["NH Black"] - rate["NH White"]) * (p["NH Black"] + p["NH White"]) / 2.0)

    per_zone = pd.DataFrame(
        {
            "endpoint": endpoint,
            "growth_zone": ZONE_ORDER,
            "white_share": p["NH White"].values,
            "black_share": p["NH Black"].values,
            "white_rate_per_1000": rate["NH White"].values,
            "black_rate_per_1000": rate["NH Black"].values,
            "distribution_contribution": dist_component.values,
            "rate_contribution": rate_component.values,
        }
    )

    dist_total = float(dist_component.sum())
    rate_total = float(rate_component.sum())
    summary = {
        "endpoint": endpoint,
        "white_overall_per_1000": overall["NH White"],
        "black_overall_per_1000": overall["NH Black"],
        "absolute_gap_per_1000": gap,
        "rate_ratio_black_white": overall["NH Black"] / overall["NH White"] if overall["NH White"] else np.nan,
        "distribution_component_per_1000": dist_total,
        "rate_component_per_1000": rate_total,
        "distribution_pct_of_gap": 100.0 * dist_total / gap if gap else np.nan,
        "rate_pct_of_gap": 100.0 * rate_total / gap if gap else np.nan,
    }
    return per_zone, pd.DataFrame([summary]), summary


def main(force: bool = False) -> None:
    log_block("Re-parsing race-stratified birth/death cells (cached, heavy)")
    cells = parse_race_cells(force=force)

    infant_zone = _zone_lookup(load_infant_surface())
    fetal_zone = _zone_lookup(load_fetal_surface())

    log_block("Kitagawa decomposition: cohort infant mortality")
    inf_births = _race_zone_table(cells["cohort_denominator"], infant_zone, "births")
    inf_deaths = _race_zone_table(cells["cohort_deaths"], infant_zone, "deaths")
    inf_zone, inf_summary_df, inf_summary = kitagawa(inf_births, inf_deaths, "Cohort infant death")

    log_block("Kitagawa decomposition: fetal mortality")
    # Fetal denominator = natality births + fetal deaths (fetuses at risk of stillbirth at delivery).
    fet_nat = _race_zone_table(cells["natality"], fetal_zone, "births")
    fet_deaths = _race_zone_table(cells["fetal_deaths"], fetal_zone, "deaths")
    fet_denom = (
        pd.concat([fet_nat, fet_deaths.rename(columns={"deaths": "births"})])
        .groupby(["race_hisp", "growth_zone"], observed=True)["births"]
        .sum()
        .reset_index()
    )
    fet_zone, fet_summary_df, fet_summary = kitagawa(fet_denom, fet_deaths, "Fetal death")

    per_zone = pd.concat([inf_zone, fet_zone], ignore_index=True)
    summary = pd.concat([inf_summary_df, fet_summary_df], ignore_index=True)
    print(summary.to_string(index=False))

    write_table(
        summary,
        "expanded_table_disparity_kitagawa_summary",
        "Kitagawa decomposition of the non-Hispanic Black versus non-Hispanic White "
        "perinatal mortality gap into a growth-distribution component (different "
        "distribution across empirical growth zones) and a zone-specific-risk component "
        "(different mortality within the same zone), gestational weeks 24-42.",
        "tab:disparity_kitagawa_summary",
        float_format="%.4f",
        also_app_data="disparity_kitagawa_summary.csv",
    )
    write_table(
        per_zone,
        "expanded_table_disparity_kitagawa_by_zone",
        "Per-growth-zone contributions to the Black-White perinatal mortality gap, with "
        "race-specific zone shares and zone-specific mortality rates.",
        "tab:disparity_kitagawa_by_zone",
        float_format="%.4f",
        also_app_data="disparity_kitagawa_by_zone.csv",
    )

    update_metrics(
        {
            "disparity_infant_gap_per_1000": inf_summary["absolute_gap_per_1000"],
            "disparity_infant_rate_ratio": inf_summary["rate_ratio_black_white"],
            "disparity_infant_distribution_pct": inf_summary["distribution_pct_of_gap"],
            "disparity_infant_rate_pct": inf_summary["rate_pct_of_gap"],
            "disparity_fetal_gap_per_1000": fet_summary["absolute_gap_per_1000"],
            "disparity_fetal_rate_ratio": fet_summary["rate_ratio_black_white"],
            "disparity_fetal_distribution_pct": fet_summary["distribution_pct_of_gap"],
            "disparity_fetal_rate_pct": fet_summary["rate_pct_of_gap"],
        }
    )
    print("\nDisparity metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
