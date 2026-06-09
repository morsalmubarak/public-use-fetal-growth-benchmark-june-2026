#!/usr/bin/env python3
"""Stage-1 aggregate analysis for the BCA fetal-growth benchmark project.

This script uses the CDC WONDER aggregate exports as a fast, reproducible
analysis surface before parsing record-level NCHS fixed-width files.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "cdc_wonder_exports"
PROCESSED = ROOT / "data" / "processed"
FIGURES = ROOT / "outputs" / "figures"
TABLES = ROOT / "outputs" / "tables"
LATEX_TABLES = ROOT / "manuscript" / "tables"

for directory in (PROCESSED, FIGURES, TABLES, LATEX_TABLES):
    directory.mkdir(parents=True, exist_ok=True)


plt.rcParams.update(
    {
        "figure.dpi": 140,
        "savefig.dpi": 300,
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.frameon": False,
    }
)
sns.set_theme(style="whitegrid", context="paper")


@dataclass
class ModelFit:
    sex: str
    n_ga_points: int
    total_births: int
    rmse_g: float
    mape_percent: float
    log_r2: float
    coefficients: str


def parse_int(value: object) -> float:
    if pd.isna(value):
        return np.nan
    text = str(value).replace(",", "").strip()
    text = re.sub(r"\s*\(.*?\)", "", text)
    if text in {"", "Suppressed", "Unreliable", "Not Applicable"}:
        return np.nan
    try:
        return float(text)
    except ValueError:
        return np.nan


def parse_week(value: object) -> float:
    if pd.isna(value):
        return np.nan
    text = str(value)
    match = re.search(r"(\d+)", text)
    return float(match.group(1)) if match else np.nan


def parse_weight_band(value: object) -> tuple[float, float, float] | tuple[float, float, float]:
    if pd.isna(value):
        return (np.nan, np.nan, np.nan)
    text = str(value)
    if "Unknown" in text or "Not" in text:
        return (np.nan, np.nan, np.nan)
    match = re.search(r"(\d+)\s*-\s*(\d+)", text)
    if not match:
        return (np.nan, np.nan, np.nan)
    low = float(match.group(1))
    high = float(match.group(2))
    return (low, high, (low + high) / 2.0)


def weighted_quantile(values: np.ndarray, weights: np.ndarray, quantiles: list[float]) -> np.ndarray:
    mask = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    values = values[mask]
    weights = weights[mask]
    if len(values) == 0:
        return np.array([np.nan] * len(quantiles))
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cdf = np.cumsum(weights) - 0.5 * weights
    cdf /= np.sum(weights)
    return np.interp(quantiles, cdf, values)


def weighted_mean(values: pd.Series, weights: pd.Series) -> float:
    mask = values.notna() & weights.notna() & (weights > 0)
    if not mask.any():
        return np.nan
    return float(np.average(values[mask], weights=weights[mask]))


def weighted_sd(values: pd.Series, weights: pd.Series) -> float:
    mask = values.notna() & weights.notna() & (weights > 0)
    if not mask.any():
        return np.nan
    avg = np.average(values[mask], weights=weights[mask])
    var = np.average((values[mask] - avg) ** 2, weights=weights[mask])
    return float(np.sqrt(var))


def weighted_corr(x: pd.Series, y: pd.Series, w: pd.Series) -> float:
    mask = x.notna() & y.notna() & w.notna() & (w > 0)
    if mask.sum() < 3:
        return np.nan
    xv = x[mask].to_numpy(float)
    yv = y[mask].to_numpy(float)
    wv = w[mask].to_numpy(float)
    mx = np.average(xv, weights=wv)
    my = np.average(yv, weights=wv)
    cov = np.average((xv - mx) * (yv - my), weights=wv)
    vx = np.average((xv - mx) ** 2, weights=wv)
    vy = np.average((yv - my) ** 2, weights=wv)
    if vx <= 0 or vy <= 0:
        return np.nan
    return float(cov / np.sqrt(vx * vy))


def clean_natality() -> pd.DataFrame:
    path = RAW / "natality_expanded_2016_2024_ga_bw_sex_singletons.txt"
    df = pd.read_csv(path, sep="\t")
    df = df.rename(
        columns={
            "Year": "year",
            "OE Gestational Age Weekly": "ga_label",
            "Infant Birth Weight 100 gram increments": "weight_label",
            "Sex of Infant": "sex",
            "Births": "births",
        }
    )
    df["year"] = df["year"].astype(int)
    df["ga_week"] = df["ga_label"].map(parse_week)
    bands = df["weight_label"].map(parse_weight_band)
    df[["weight_low_g", "weight_high_g", "weight_mid_g"]] = pd.DataFrame(bands.tolist(), index=df.index)
    df["births"] = df["births"].map(parse_int)
    df = df.dropna(subset=["ga_week", "weight_mid_g", "births"])
    df = df[df["births"] > 0].copy()
    df["sex"] = df["sex"].replace({"Female": "Female", "Male": "Male"})
    return df


def clean_lbd() -> pd.DataFrame:
    path = RAW / "linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons.txt"
    df = pd.read_csv(path, sep="\t")
    df = df.rename(
        columns={
            "Year of Death": "year",
            "OE Gestational Age Weekly": "ga_label",
            "Infant Birth Weight 100 gram increments": "weight_label",
            "Sex": "sex",
            "Deaths": "infant_deaths",
            "Births": "linked_births",
            "Death Rate": "infant_death_rate_per_1000",
        }
    )
    df["year"] = df["year"].astype(int)
    df["ga_week"] = df["ga_label"].map(parse_week)
    bands = df["weight_label"].map(parse_weight_band)
    df[["weight_low_g", "weight_high_g", "weight_mid_g"]] = pd.DataFrame(bands.tolist(), index=df.index)
    for col in ["infant_deaths", "linked_births", "infant_death_rate_per_1000"]:
        df[col] = df[col].map(parse_int)
    df = df.dropna(subset=["ga_week", "weight_mid_g", "infant_deaths", "linked_births"])
    df = df[df["linked_births"] > 0].copy()
    df["infant_death_rate_calc"] = df["infant_deaths"] / df["linked_births"] * 1000
    return df


def clean_fetal() -> pd.DataFrame:
    path = RAW / "fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons.txt"
    df = pd.read_csv(path, sep="\t")
    df = df.rename(
        columns={
            "Year": "year",
            "OE Gestational Age Weekly": "ga_label",
            "Infant Delivery Weight 100 gram increments": "weight_label",
            "Sex": "sex",
            "Fetal Deaths": "fetal_deaths",
        }
    )
    df["year"] = df["year"].astype(int)
    df["ga_week"] = df["ga_label"].map(parse_week)
    bands = df["weight_label"].map(parse_weight_band)
    df[["weight_low_g", "weight_high_g", "weight_mid_g"]] = pd.DataFrame(bands.tolist(), index=df.index)
    df["fetal_deaths"] = df["fetal_deaths"].map(parse_int)
    df = df.dropna(subset=["ga_week", "weight_mid_g", "fetal_deaths"])
    df = df[df["fetal_deaths"] > 0].copy()
    return df


def summarize_growth(natality: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (sex, ga), g in natality.groupby(["sex", "ga_week"], observed=True):
        vals = g["weight_mid_g"].to_numpy(float)
        weights = g["births"].to_numpy(float)
        q01, q03, q05, q10, q25, q50, q75, q90, q95, q97, q99 = weighted_quantile(
            vals, weights, [0.01, 0.03, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.97, 0.99]
        )
        rows.append(
            {
                "sex": sex,
                "ga_week": ga,
                "births": int(g["births"].sum()),
                "mean_weight_g": weighted_mean(g["weight_mid_g"], g["births"]),
                "sd_weight_g": weighted_sd(g["weight_mid_g"], g["births"]),
                "p01_g": q01,
                "p03_g": q03,
                "p05_g": q05,
                "p10_g": q10,
                "p25_g": q25,
                "p50_g": q50,
                "p75_g": q75,
                "p90_g": q90,
                "p95_g": q95,
                "p97_g": q97,
                "p99_g": q99,
            }
        )
    out = pd.DataFrame(rows).sort_values(["sex", "ga_week"])
    return out


def fit_growth_models(growth: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    pred_rows = []
    fit_rows: list[ModelFit] = []
    for sex, g in growth.groupby("sex"):
        fit = g[(g["ga_week"].between(22, 42)) & (g["births"] >= 100)].copy()
        x = fit["ga_week"].to_numpy(float)
        y = np.log(fit["mean_weight_g"].to_numpy(float))
        w = np.sqrt(fit["births"].to_numpy(float))
        coeff = np.polyfit(x, y, deg=3, w=w)
        yhat = np.polyval(coeff, x)
        pred = np.exp(yhat)
        rmse = float(np.sqrt(np.average((fit["mean_weight_g"] - pred) ** 2, weights=fit["births"])))
        mape = float(np.average(np.abs(fit["mean_weight_g"] - pred) / fit["mean_weight_g"], weights=fit["births"]) * 100)
        ss_res = float(np.sum((y - yhat) ** 2))
        ss_tot = float(np.sum((y - y.mean()) ** 2))
        r2 = 1 - ss_res / ss_tot if ss_tot else np.nan
        fit_rows.append(
            ModelFit(
                sex=sex,
                n_ga_points=len(fit),
                total_births=int(fit["births"].sum()),
                rmse_g=rmse,
                mape_percent=mape,
                log_r2=r2,
                coefficients="; ".join(f"{c:.8g}" for c in coeff),
            )
        )
        all_x = g["ga_week"].to_numpy(float)
        expected = np.exp(np.polyval(coeff, all_x))
        tmp = g[["sex", "ga_week", "births", "mean_weight_g", "sd_weight_g", "p10_g", "p50_g", "p90_g"]].copy()
        tmp["expected_weight_g"] = expected
        tmp["expected_minus_mean_g"] = tmp["expected_weight_g"] - tmp["mean_weight_g"]
        pred_rows.append(tmp)
    return pd.concat(pred_rows, ignore_index=True), pd.DataFrame([r.__dict__ for r in fit_rows])


def add_expected_metrics(df: pd.DataFrame, curve: pd.DataFrame, count_col: str) -> pd.DataFrame:
    out = df.merge(curve[["sex", "ga_week", "expected_weight_g", "sd_weight_g", "p10_g", "p90_g"]], on=["sex", "ga_week"], how="left")
    out["relative_residual"] = (out["weight_mid_g"] - out["expected_weight_g"]) / out["expected_weight_g"]
    out["abs_relative_residual"] = out["relative_residual"].abs()
    out["z_residual"] = (out["weight_mid_g"] - out["expected_weight_g"]) / out["sd_weight_g"]
    out["growth_zone"] = np.select(
        [
            out["weight_mid_g"] < out["p10_g"],
            out["weight_mid_g"] > out["p90_g"],
        ],
        ["Below empirical p10", "Above empirical p90"],
        default="Empirical p10-p90",
    )
    out["has_expected"] = out["expected_weight_g"].notna()
    out = out[out[count_col].notna()].copy()
    return out


def make_fetal_mortality(fetal: pd.DataFrame, natality: pd.DataFrame) -> pd.DataFrame:
    live = natality[natality["year"].between(2016, 2024)].groupby(
        ["year", "ga_week", "weight_mid_g", "sex"], as_index=False, observed=True
    )["births"].sum()
    deaths = fetal[fetal["year"].between(2016, 2024)].groupby(
        ["year", "ga_week", "weight_mid_g", "sex"], as_index=False, observed=True
    )["fetal_deaths"].sum()
    out = deaths.merge(live, on=["year", "ga_week", "weight_mid_g", "sex"], how="left")
    out["births"] = out["births"].fillna(0)
    out["fetal_mortality_denominator"] = out["fetal_deaths"] + out["births"]
    out["fetal_mortality_rate_per_1000"] = out["fetal_deaths"] / out["fetal_mortality_denominator"] * 1000
    return out


def aggregate_surface(df: pd.DataFrame, value: str, weight: str | None = None, min_weight: float = 0) -> pd.DataFrame:
    g = df.copy()
    if weight is not None:
        g = g[g[weight] >= min_weight]
        num = (g[value] * g[weight]).groupby([g["ga_week"], g["weight_mid_g"]]).sum()
        den = g[weight].groupby([g["ga_week"], g["weight_mid_g"]]).sum()
        s = (num / den).reset_index(name=value)
    else:
        s = g.groupby(["ga_week", "weight_mid_g"], as_index=False, observed=True)[value].sum()
    return s


def plot_live_birth_heatmap(natality: pd.DataFrame) -> None:
    agg = natality.groupby(["ga_week", "weight_mid_g"], as_index=False, observed=True)["births"].sum()
    agg = agg[(agg["ga_week"].between(20, 44)) & (agg["weight_mid_g"].between(300, 5500))]
    pivot = agg.pivot(index="weight_mid_g", columns="ga_week", values="births").sort_index(ascending=False)
    fig, ax = plt.subplots(figsize=(9, 7))
    sns.heatmap(np.log10(pivot + 1), cmap="viridis", ax=ax, cbar_kws={"label": "log10(live births + 1)"})
    ax.set_title("U.S. singleton live-birth density by gestational age and birthweight")
    ax.set_xlabel("Obstetric-estimate gestational age (weeks)")
    ax.set_ylabel("Birthweight midpoint (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "fig1_live_birth_density_heatmap.png")
    plt.close(fig)


def plot_growth_curves(growth: pd.DataFrame, curve: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.5))
    colors = {"Female": "#2166ac", "Male": "#b2182b"}
    for sex, g in growth[growth["ga_week"].between(20, 44)].groupby("sex"):
        ax.plot(g["ga_week"], g["p50_g"], color=colors.get(sex), lw=2, label=f"{sex} median")
        ax.fill_between(g["ga_week"], g["p10_g"], g["p90_g"], color=colors.get(sex), alpha=0.16, label=f"{sex} p10-p90")
        c = curve[(curve["sex"] == sex) & curve["ga_week"].between(20, 44)]
        ax.plot(c["ga_week"], c["expected_weight_g"], color=colors.get(sex), lw=1.5, ls="--", label=f"{sex} fitted curve")
    ax.set_title("Empirical singleton birthweight curves and fitted low-parameter growth curve")
    ax.set_xlabel("Obstetric-estimate gestational age (weeks)")
    ax.set_ylabel("Birthweight (g)")
    ax.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig2_growth_curves_by_sex.png")
    plt.close(fig)


def plot_infant_mortality_surface(lbd: pd.DataFrame) -> None:
    agg = lbd.groupby(["ga_week", "weight_mid_g"], as_index=False, observed=True)[["infant_deaths", "linked_births"]].sum()
    agg = agg[(agg["linked_births"] >= 20) & agg["ga_week"].between(20, 44) & agg["weight_mid_g"].between(300, 5500)]
    agg["rate"] = agg["infant_deaths"] / agg["linked_births"] * 1000
    pivot = agg.pivot(index="weight_mid_g", columns="ga_week", values="rate").sort_index(ascending=False)
    fig, ax = plt.subplots(figsize=(9, 7))
    sns.heatmap(np.log10(pivot + 0.1), cmap="magma", ax=ax, cbar_kws={"label": "log10(infant deaths per 1,000 + 0.1)"})
    ax.set_title("Infant mortality risk surface among singleton linked births")
    ax.set_xlabel("Obstetric-estimate gestational age (weeks)")
    ax.set_ylabel("Birthweight midpoint (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "fig3_infant_mortality_surface.png")
    plt.close(fig)


def plot_fetal_mortality_surface(fetal_mort: pd.DataFrame) -> None:
    agg = fetal_mort.groupby(["ga_week", "weight_mid_g"], as_index=False, observed=True)[
        ["fetal_deaths", "births", "fetal_mortality_denominator"]
    ].sum()
    agg = agg[(agg["fetal_mortality_denominator"] >= 20) & agg["ga_week"].between(20, 44) & agg["weight_mid_g"].between(300, 5500)]
    agg["rate"] = agg["fetal_deaths"] / agg["fetal_mortality_denominator"] * 1000
    pivot = agg.pivot(index="weight_mid_g", columns="ga_week", values="rate").sort_index(ascending=False)
    fig, ax = plt.subplots(figsize=(9, 7))
    sns.heatmap(np.log10(pivot + 0.1), cmap="rocket_r", ax=ax, cbar_kws={"label": "log10(fetal deaths per 1,000 + 0.1)"})
    ax.set_title("Fetal mortality risk surface among singleton pregnancies, 2016-2024")
    ax.set_xlabel("Obstetric-estimate gestational age (weeks)")
    ax.set_ylabel("Delivery/birthweight midpoint (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "fig4_fetal_mortality_surface.png")
    plt.close(fig)


def plot_residual_risk(lbd_m: pd.DataFrame, fetal_m: pd.DataFrame) -> pd.DataFrame:
    rows = []
    lbd = lbd_m[lbd_m["has_expected"] & lbd_m["ga_week"].between(24, 42) & (lbd_m["linked_births"] >= 20)].copy()
    fetal = fetal_m[fetal_m["has_expected"] & fetal_m["ga_week"].between(24, 42) & (fetal_m["fetal_mortality_denominator"] >= 20)].copy()
    bins = [-np.inf, -0.50, -0.35, -0.20, -0.10, 0.0, 0.10, 0.20, 0.35, 0.50, np.inf]
    labels = ["<-50%", "-50 to -35%", "-35 to -20%", "-20 to -10%", "-10 to 0%", "0 to 10%", "10 to 20%", "20 to 35%", "35 to 50%", ">50%"]
    for label, df, death_col, denom_col, rate_name in [
        ("Infant mortality", lbd, "infant_deaths", "linked_births", "deaths_per_1000"),
        ("Fetal mortality", fetal, "fetal_deaths", "fetal_mortality_denominator", "deaths_per_1000"),
    ]:
        tmp = df.copy()
        tmp["residual_bin"] = pd.cut(tmp["relative_residual"], bins=bins, labels=labels, ordered=True)
        grouped = tmp.groupby("residual_bin", observed=True).agg({death_col: "sum", denom_col: "sum"}).reset_index()
        grouped["outcome"] = label
        grouped["deaths_per_1000"] = grouped[death_col] / grouped[denom_col] * 1000
        grouped["deaths"] = grouped[death_col]
        grouped["denominator"] = grouped[denom_col]
        rows.append(grouped[["outcome", "residual_bin", "deaths", "denominator", "deaths_per_1000"]])
    risk = pd.concat(rows, ignore_index=True)
    fig, ax = plt.subplots(figsize=(9, 5.2))
    sns.lineplot(data=risk, x="residual_bin", y="deaths_per_1000", hue="outcome", marker="o", ax=ax)
    ax.set_title("Outcome risk by deviation from fitted expected birthweight")
    ax.set_xlabel("Relative residual from fitted expected weight")
    ax.set_ylabel("Deaths per 1,000")
    ax.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig5_residual_risk_curves.png")
    plt.close(fig)
    return risk


def plot_sex_difference(growth: pd.DataFrame) -> pd.DataFrame:
    wide = growth.pivot(index="ga_week", columns="sex", values="mean_weight_g").reset_index()
    wide["male_minus_female_g"] = wide["Male"] - wide["Female"]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    s = wide[wide["ga_week"].between(20, 44)]
    ax.plot(s["ga_week"], s["male_minus_female_g"], color="#4d9221", lw=2)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title("Male-female difference in weighted mean singleton birthweight")
    ax.set_xlabel("Obstetric-estimate gestational age (weeks)")
    ax.set_ylabel("Male minus female mean birthweight (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "fig6_sex_difference_by_ga.png")
    plt.close(fig)
    return wide


def zone_risk_tables(lbd_m: pd.DataFrame, fetal_m: pd.DataFrame) -> pd.DataFrame:
    lbd = lbd_m[lbd_m["has_expected"] & lbd_m["ga_week"].between(24, 42)].copy()
    fetal = fetal_m[fetal_m["has_expected"] & fetal_m["ga_week"].between(24, 42)].copy()
    rows = []
    for zone, g in lbd.groupby("growth_zone", observed=True):
        deaths = g["infant_deaths"].sum()
        births = g["linked_births"].sum()
        rows.append(
            {
                "outcome": "Infant death",
                "growth_zone": zone,
                "deaths": deaths,
                "denominator": births,
                "rate_per_1000": deaths / births * 1000,
            }
        )
    for zone, g in fetal.groupby("growth_zone", observed=True):
        deaths = g["fetal_deaths"].sum()
        denom = g["fetal_mortality_denominator"].sum()
        rows.append(
            {
                "outcome": "Fetal death",
                "growth_zone": zone,
                "deaths": deaths,
                "denominator": denom,
                "rate_per_1000": deaths / denom * 1000,
            }
        )
    return pd.DataFrame(rows)


def correlations(lbd_m: pd.DataFrame, fetal_m: pd.DataFrame) -> pd.DataFrame:
    rows = []
    datasets = [
        ("Infant mortality", lbd_m, "infant_death_rate_calc", "linked_births"),
        ("Fetal mortality", fetal_m, "fetal_mortality_rate_per_1000", "fetal_mortality_denominator"),
    ]
    for name, df, outcome, weight in datasets:
        tmp = df[df["has_expected"] & df["ga_week"].between(24, 42) & (df[weight] >= 20)].copy()
        for predictor in ["abs_relative_residual", "relative_residual", "z_residual", "weight_mid_g", "ga_week"]:
            mask = tmp[predictor].notna() & tmp[outcome].notna()
            pearson = stats.pearsonr(tmp.loc[mask, predictor], tmp.loc[mask, outcome]).statistic if mask.sum() >= 3 else np.nan
            spearman = stats.spearmanr(tmp.loc[mask, predictor], tmp.loc[mask, outcome]).statistic if mask.sum() >= 3 else np.nan
            wcorr = weighted_corr(tmp[predictor], tmp[outcome], tmp[weight])
            rows.append(
                {
                    "outcome": name,
                    "predictor": predictor,
                    "n_cells": int(mask.sum()),
                    "pearson_r": pearson,
                    "spearman_r": spearman,
                    "weighted_pearson_r": wcorr,
                }
            )
    return pd.DataFrame(rows)


def extreme_risk_tables(lbd_m: pd.DataFrame, fetal_m: pd.DataFrame) -> pd.DataFrame:
    lbd = lbd_m[(lbd_m["linked_births"] >= 100) & lbd_m["ga_week"].between(22, 42)].copy()
    lbd["rate"] = lbd["infant_deaths"] / lbd["linked_births"] * 1000
    fetal = fetal_m[(fetal_m["fetal_mortality_denominator"] >= 100) & fetal_m["ga_week"].between(22, 42)].copy()
    fetal["rate"] = fetal["fetal_deaths"] / fetal["fetal_mortality_denominator"] * 1000
    rows = []
    for outcome, df, death_col, denom_col in [
        ("Infant death", lbd, "infant_deaths", "linked_births"),
        ("Fetal death", fetal, "fetal_deaths", "fetal_mortality_denominator"),
    ]:
        top = df.nlargest(15, "rate")
        for _, r in top.iterrows():
            rows.append(
                {
                    "outcome": outcome,
                    "year": int(r["year"]),
                    "sex": r["sex"],
                    "ga_week": int(r["ga_week"]),
                    "weight_mid_g": int(r["weight_mid_g"]),
                    "deaths": int(r[death_col]),
                    "denominator": int(r[denom_col]),
                    "rate_per_1000": r["rate"],
                    "growth_zone": r.get("growth_zone", ""),
                    "relative_residual": r.get("relative_residual", np.nan),
                }
            )
    return pd.DataFrame(rows)


def save_latex_table(df: pd.DataFrame, filename: str, caption: str, label: str, float_format: str = "%.3f") -> None:
    out = LATEX_TABLES / filename
    text = df.to_latex(index=False, caption=caption, label=label, escape=True, float_format=float_format)
    out.write_text(text, encoding="utf-8")


def main() -> int:
    natality = clean_natality()
    lbd = clean_lbd()
    fetal = clean_fetal()

    natality.to_parquet(PROCESSED / "wonder_natality_clean.parquet", index=False)
    lbd.to_parquet(PROCESSED / "wonder_linked_birth_infant_death_clean.parquet", index=False)
    fetal.to_parquet(PROCESSED / "wonder_fetal_deaths_clean.parquet", index=False)

    growth = summarize_growth(natality)
    curve, fit_summary = fit_growth_models(growth)

    natality_m = add_expected_metrics(natality, curve, "births")
    lbd_m = add_expected_metrics(lbd, curve, "linked_births")
    fetal_mort = make_fetal_mortality(fetal, natality)
    fetal_m = add_expected_metrics(fetal_mort, curve, "fetal_mortality_denominator")

    growth.to_csv(TABLES / "table_growth_curve_summary.csv", index=False)
    curve.to_csv(TABLES / "table_fitted_growth_curve.csv", index=False)
    fit_summary.to_csv(TABLES / "table_growth_model_fit.csv", index=False)
    natality_m.to_parquet(PROCESSED / "wonder_natality_with_growth_metrics.parquet", index=False)
    lbd_m.to_parquet(PROCESSED / "wonder_lbd_with_growth_metrics.parquet", index=False)
    fetal_m.to_parquet(PROCESSED / "wonder_fetal_mortality_with_growth_metrics.parquet", index=False)

    data_inventory = pd.DataFrame(
        [
            {"dataset": "CDC WONDER Natality Expanded", "years": "2016-2024", "rows": len(natality), "primary_count": int(natality["births"].sum())},
            {
                "dataset": "CDC WONDER Linked Birth/Infant Death Expanded",
                "years": "2017-2023 period",
                "rows": len(lbd),
                "primary_count": int(lbd["infant_deaths"].sum()),
            },
            {"dataset": "CDC WONDER Fetal Deaths Expanded", "years": "2014-2024", "rows": len(fetal), "primary_count": int(fetal["fetal_deaths"].sum())},
        ]
    )
    data_inventory.to_csv(TABLES / "table_data_inventory.csv", index=False)

    plot_live_birth_heatmap(natality)
    plot_growth_curves(growth, curve)
    plot_infant_mortality_surface(lbd)
    plot_fetal_mortality_surface(fetal_m)
    residual_risk = plot_residual_risk(lbd_m, fetal_m)
    sex_diff = plot_sex_difference(growth)

    risk_zone = zone_risk_tables(lbd_m, fetal_m)
    corr = correlations(lbd_m, fetal_m)
    extremes = extreme_risk_tables(lbd_m, fetal_m)

    residual_risk.to_csv(TABLES / "table_residual_risk_bins.csv", index=False)
    sex_diff.to_csv(TABLES / "table_sex_difference_by_ga.csv", index=False)
    risk_zone.to_csv(TABLES / "table_risk_by_growth_zone.csv", index=False)
    corr.to_csv(TABLES / "table_correlation_summary.csv", index=False)
    extremes.to_csv(TABLES / "table_highest_risk_cells.csv", index=False)

    save_latex_table(data_inventory, "data_inventory.tex", "Public aggregate datasets used in the stage-1 analysis.", "tab:data_inventory")
    save_latex_table(
        fit_summary[["sex", "n_ga_points", "total_births", "rmse_g", "mape_percent", "log_r2"]],
        "growth_model_fit.tex",
        "Fit of low-parameter log-cubic growth curve to weighted empirical mean birthweight, restricted to 22-42 weeks.",
        "tab:growth_model_fit",
    )
    save_latex_table(
        risk_zone.sort_values(["outcome", "growth_zone"]),
        "risk_by_growth_zone.tex",
        "Outcome rates by empirical growth zone, restricted to 24-42 weeks.",
        "tab:risk_by_growth_zone",
    )
    save_latex_table(
        corr.sort_values(["outcome", "predictor"]),
        "correlation_summary.tex",
        "Aggregate-bin correlations between growth-derived predictors and mortality rates, restricted to 24-42 weeks and cells with denominator at least 20.",
        "tab:correlation_summary",
    )
    save_latex_table(
        residual_risk,
        "residual_risk_bins.tex",
        "Outcome rates by relative residual bins from fitted expected birthweight.",
        "tab:residual_risk_bins",
    )
    save_latex_table(
        extremes.head(20),
        "highest_risk_cells.tex",
        "Highest-risk aggregate cells with denominator at least 100. These cells are descriptive and should not be overinterpreted without record-level adjustment.",
        "tab:highest_risk_cells",
    )
    save_latex_table(
        sex_diff[sex_diff["ga_week"].between(22, 42)],
        "sex_difference_by_ga.tex",
        "Male-female difference in weighted mean singleton birthweight by gestational age.",
        "tab:sex_difference_by_ga",
    )

    summary_lines = [
        "# Stage-1 Analysis Summary",
        "",
        f"Natality rows after cleaning: {len(natality):,}; live births represented: {int(natality['births'].sum()):,}.",
        f"Linked birth-infant death rows after cleaning: {len(lbd):,}; infant deaths represented: {int(lbd['infant_deaths'].sum()):,}.",
        f"Fetal death rows after cleaning: {len(fetal):,}; fetal deaths represented: {int(fetal['fetal_deaths'].sum()):,}.",
        "",
        "Generated figures:",
        *[f"- {p.name}" for p in sorted(FIGURES.glob("fig*.png"))],
        "",
        "Generated tables:",
        *[f"- {p.name}" for p in sorted(TABLES.glob("table_*.csv"))],
    ]
    (ROOT / "outputs" / "analysis_summary.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    print("\n".join(summary_lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
