#!/usr/bin/env python3
"""Growth-standard adjudication by mortality discrimination (Iteration 2).

A long-standing clinical debate asks which growth standard best identifies
fetuses/infants at risk: a population (descriptive) standard, a customized
(GROW-style, adjusted for sex and maternal characteristics) standard, or a
prescriptive international standard (INTERGROWTH-21st, WHO). This module
adjudicates them on a single objective criterion -- how well each standard's
size-for-gestational-age deviation discriminates perinatal mortality in the
national data -- using out-of-sample weighted AUC.

Two comparisons are produced:
  Part A. External-standard adjudication on the full (sex x GA x weight-band)
          surface: population empirical centiles vs WHO and INTERGROWTH-21st
          estimated-fetal-weight references. Each standard defines a relative
          size deviation; a common grouped-binomial model form
          (GA, GA^2, deviation, |deviation|) is trained on early years and
          validated on later years.
  Part B. Customization test on race-stratified cells (non-Hispanic White and
          Black): does a customized sex + maternal-race centile improve mortality
          discrimination over the population centile? Customized medians are
          empirical race x sex x GA birthweight medians from the public natality
          file (the role NICHD's race-specific standards play; the local NICHD
          tables are biometry-only and not birthweight-comparable).

All medians and outcomes are deterministic functions of public source data.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_expanded_public_data_analysis as R  # noqa: E402
from extended_analysis_common import (  # noqa: E402
    PROCESSED,
    load_fetal_surface,
    load_infant_surface,
    log_block,
    update_metrics,
    weighted_auc_from_cells,
    write_table,
)


GA_LO, GA_HI = 24, 40
MIN_DENOM = 50
RACES = ["NH White", "NH Black"]

TEMPORAL_SPLIT = {
    "Cohort infant death": (list(range(2016, 2021)), [2021, 2022, 2023]),
    "Fetal death": (list(range(2016, 2022)), [2022, 2023, 2024]),
}


def _interp_map(ga_vals: np.ndarray, values: np.ndarray) -> dict[int, float]:
    order = np.argsort(ga_vals)
    ga_vals, values = ga_vals[order], values[order]
    out = {}
    for ga in range(GA_LO, GA_HI + 1):
        out[ga] = float(np.interp(ga, ga_vals, values))
    return out


def population_sex_median() -> pd.DataFrame:
    df = pd.read_csv(PROCESSED / "sex_specific_ga_mean_birthweight.csv")
    return df[["sex", "ga_week", "p50_g"]].rename(columns={"p50_g": "pop_median_g"})


def who_efw_median() -> dict[int, float]:
    who = pd.read_parquet(PROCESSED / "expanded_who_fetal_growth_long.parquet")
    sub = who[(who["measure"] == "EFW") & (who["percentile"] == 50)]
    return _interp_map(sub["ga_week"].to_numpy(float), sub["value"].to_numpy(float))


def intergrowth_efw_median() -> dict[int, float]:
    ig = pd.read_parquet(PROCESSED / "expanded_intergrowth_efw_long.parquet")
    sub = ig[ig["percentile"] == 50]
    return _interp_map(sub["ga_week"].to_numpy(float), sub["value"].to_numpy(float))


def _fit_auc(train: pd.DataFrame, valid: pd.DataFrame, dev_col: str) -> float:
    x_cols = ["const", "ga", "ga2", "sex_Male", dev_col, f"abs_{dev_col}"]

    def design(df: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame(index=df.index)
        out["const"] = 1.0
        out["ga"] = df["ga_week"].astype(float)
        out["ga2"] = out["ga"] ** 2
        out["sex_Male"] = (df["sex"] == "Male").astype(float)
        out[dev_col] = df[dev_col].astype(float)
        out[f"abs_{dev_col}"] = df[dev_col].abs().astype(float)
        return out[x_cols].astype(float)

    xt = design(train)
    fit = sm.GLM(
        train["death_rate"].to_numpy(float),
        xt,
        family=sm.families.Binomial(),
        var_weights=train["denom"].to_numpy(float),
    ).fit(maxiter=200)
    xv = design(valid)
    preds = np.clip(fit.predict(xv), 1e-12, 1 - 1e-12)
    return weighted_auc_from_cells(valid["death_rate"].to_numpy(float), valid["denom"].to_numpy(float), preds)


def external_adjudication() -> pd.DataFrame:
    pop = population_sex_median()
    who = who_efw_median()
    ig = intergrowth_efw_median()

    rows = []
    for outcome, surface, deaths_col, denom_col in [
        ("Cohort infant death", load_infant_surface(), "cohort_infant_deaths", "cohort_denominator_births"),
        ("Fetal death", load_fetal_surface(), "fetal_deaths", "denominator_births_plus_fetal_deaths"),
    ]:
        df = surface[(surface["ga_week"].between(GA_LO, GA_HI)) & (surface[denom_col] >= MIN_DENOM)].copy()
        df = df[np.isfinite(df[deaths_col]) & (df[deaths_col] >= 0) & (df[deaths_col] <= df[denom_col])].copy()
        df = df.merge(pop, on=["sex", "ga_week"], how="left")
        df["w"] = df["weight_mid_g"].astype(float)
        df["dev_population"] = (df["w"] - df["pop_median_g"]) / df["pop_median_g"]
        df["dev_who"] = df.apply(lambda r: (r["w"] - who[int(r["ga_week"])]) / who[int(r["ga_week"])], axis=1)
        df["dev_intergrowth"] = df.apply(lambda r: (r["w"] - ig[int(r["ga_week"])]) / ig[int(r["ga_week"])], axis=1)
        df["denom"] = df[denom_col].astype(float)
        df["death_rate"] = df[deaths_col] / df["denom"]

        train_years, valid_years = TEMPORAL_SPLIT[outcome]
        train = df[df["year"].isin(train_years)].copy()
        valid = df[df["year"].isin(valid_years)].copy()
        for label, dev_col in [
            ("Population (empirical, sex-specific)", "dev_population"),
            ("WHO fetal growth (EFW)", "dev_who"),
            ("INTERGROWTH-21st (EFW)", "dev_intergrowth"),
        ]:
            auc = _fit_auc(train, valid, dev_col)
            rows.append(
                {
                    "comparison": "External standards",
                    "outcome": outcome,
                    "standard": label,
                    "validation_weighted_auc": float(auc),
                    "n_validation_cells": int(len(valid)),
                }
            )
    return pd.DataFrame(rows)


def _race_stratified_cells(outcome: str) -> pd.DataFrame:
    if outcome == "Cohort infant death":
        births = pd.read_parquet(PROCESSED / "expanded_race_cohort_denominator_cells.parquet")
        deaths = pd.read_parquet(PROCESSED / "expanded_race_cohort_infant_death_cells.parquet")
        merged = births.merge(deaths, on=["year", "race_hisp", "sex", "ga_week", "weight_band_g"], how="left")
        merged["deaths"] = merged["deaths"].fillna(0.0)
        merged["denom"] = merged["births"].astype(float)
    else:
        nat = pd.read_parquet(PROCESSED / "expanded_race_natality_cells.parquet")
        fdeaths = pd.read_parquet(PROCESSED / "expanded_race_fetal_death_cells.parquet")
        merged = nat.merge(fdeaths, on=["year", "race_hisp", "sex", "ga_week", "weight_band_g"], how="outer")
        merged["births"] = merged["births"].fillna(0.0)
        merged["deaths"] = merged["deaths"].fillna(0.0)
        merged["denom"] = merged["births"] + merged["deaths"]
    merged = merged[merged["race_hisp"].isin(RACES) & merged["ga_week"].between(GA_LO, GA_HI)].copy()
    merged["weight_mid_g"] = merged["weight_band_g"].astype(float) + 50.0
    return merged


def _customized_median(outcome: str) -> pd.DataFrame:
    """Empirical race x sex x GA median birthweight from public natality cells."""

    nat = pd.read_parquet(PROCESSED / "expanded_race_natality_cells.parquet")
    nat = nat[nat["race_hisp"].isin(RACES)].copy()
    nat["weight_mid_g"] = nat["weight_band_g"].astype(float) + 50.0
    rows = []
    for (race, sex, ga), grp in nat.groupby(["race_hisp", "sex", "ga_week"], observed=True):
        med = R.weighted_quantile(grp["weight_mid_g"].to_numpy(float), grp["births"].to_numpy(float), [0.5])[0]
        rows.append({"race_hisp": race, "sex": sex, "ga_week": ga, "cust_median_g": float(med)})
    return pd.DataFrame(rows)


def customization_test() -> pd.DataFrame:
    pop = population_sex_median()
    rows = []
    for outcome in ["Cohort infant death", "Fetal death"]:
        cells = _race_stratified_cells(outcome)
        cust = _customized_median(outcome)
        cells = cells.merge(pop, on=["sex", "ga_week"], how="left")
        cells = cells.merge(cust, on=["race_hisp", "sex", "ga_week"], how="left")
        cells = cells[cells["denom"] >= MIN_DENOM].copy()
        cells = cells[np.isfinite(cells["pop_median_g"]) & np.isfinite(cells["cust_median_g"])].copy()
        cells["dev_population"] = (cells["weight_mid_g"] - cells["pop_median_g"]) / cells["pop_median_g"]
        cells["dev_customized"] = (cells["weight_mid_g"] - cells["cust_median_g"]) / cells["cust_median_g"]
        cells["death_rate"] = cells["deaths"] / cells["denom"]

        train_years, valid_years = TEMPORAL_SPLIT[outcome]
        train = cells[cells["year"].isin(train_years)].copy()
        valid = cells[cells["year"].isin(valid_years)].copy()
        for label, dev_col in [
            ("Population (sex-specific)", "dev_population"),
            ("Customized (sex + maternal race)", "dev_customized"),
        ]:
            auc = _fit_auc(train, valid, dev_col)
            rows.append(
                {
                    "comparison": "Population vs customized (NH White + NH Black cells)",
                    "outcome": outcome,
                    "standard": label,
                    "validation_weighted_auc": float(auc),
                    "n_validation_cells": int(len(valid)),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    log_block("External standard adjudication (population vs WHO vs INTERGROWTH)")
    ext = external_adjudication()
    print(ext.to_string(index=False))

    log_block("Customization test (population vs customized sex + maternal race)")
    cust = customization_test()
    print(cust.to_string(index=False))

    full = pd.concat([ext, cust], ignore_index=True)
    write_table(
        full,
        "expanded_table_standards_adjudication",
        "Growth-standard adjudication by out-of-sample mortality discrimination. Each "
        "standard's relative size-for-gestational-age deviation is entered (with its "
        "absolute value, plus GA and GA^2) into a common grouped-binomial model trained "
        "on early years and validated on later years; the reported weighted AUC measures "
        "how well each standard ranks perinatal mortality.",
        "tab:standards_adjudication",
        float_format="%.4f",
        also_app_data="standards_adjudication.csv",
    )

    def _auc(df: pd.DataFrame, outcome: str, standard: str) -> float:
        sub = df[(df["outcome"] == outcome) & (df["standard"] == standard)]
        return float(sub["validation_weighted_auc"].iloc[0]) if not sub.empty else float("nan")

    update_metrics(
        {
            "std_infant_population_auc": _auc(ext, "Cohort infant death", "Population (empirical, sex-specific)"),
            "std_infant_who_auc": _auc(ext, "Cohort infant death", "WHO fetal growth (EFW)"),
            "std_infant_intergrowth_auc": _auc(ext, "Cohort infant death", "INTERGROWTH-21st (EFW)"),
            "std_fetal_population_auc": _auc(ext, "Fetal death", "Population (empirical, sex-specific)"),
            "std_fetal_who_auc": _auc(ext, "Fetal death", "WHO fetal growth (EFW)"),
            "std_fetal_intergrowth_auc": _auc(ext, "Fetal death", "INTERGROWTH-21st (EFW)"),
            "std_infant_customized_auc": _auc(cust, "Cohort infant death", "Customized (sex + maternal race)"),
            "std_infant_pop_race_auc": _auc(cust, "Cohort infant death", "Population (sex-specific)"),
            "std_fetal_customized_auc": _auc(cust, "Fetal death", "Customized (sex + maternal race)"),
            "std_fetal_pop_race_auc": _auc(cust, "Fetal death", "Population (sex-specific)"),
        }
    )
    print("\nStandards adjudication metrics written to extended_analysis_summary.json")


if __name__ == "__main__":
    main()
