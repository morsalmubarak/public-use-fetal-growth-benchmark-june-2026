#!/usr/bin/env python3
"""Shared helpers for the extended (Iteration 1-3) public-data analyses.

These modules consume the deterministic processed surfaces written by
``run_expanded_public_data_analysis.py`` (the cached parquet files in
``data/processed/``) and emit additional auditable tables, figures, and a
machine-readable metric store (``outputs/extended_analysis_summary.json``).

No simulated, invented, manually typed, or placeholder outcome values are
introduced. Every value is a deterministic transform of public source data.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
OUTPUTS = ROOT / "outputs"
TABLES = OUTPUTS / "expanded_tables"
FIGURES = OUTPUTS / "expanded_figures"
LATEX_TABLES = ROOT / "manuscript" / "expanded_tables"
MANUSCRIPT_TABLES = ROOT / "manuscript" / "tables"
MANUSCRIPT_FIGURES = ROOT / "manuscript" / "figures"
APP_DATA = ROOT / "app_data"
APP_ASSETS = ROOT / "app_assets"
DOCS = ROOT / "docs"
METRIC_STORE = OUTPUTS / "extended_analysis_summary.json"

for _d in (TABLES, FIGURES, LATEX_TABLES, MANUSCRIPT_TABLES, MANUSCRIPT_FIGURES, APP_DATA, APP_ASSETS):
    _d.mkdir(parents=True, exist_ok=True)


MODEL_ORDER = ["ga_only", "percentile_zone", "residual", "bca_residual", "surface"]
MODEL_LABELS = {
    "ga_only": "GA only",
    "percentile_zone": "GA + p10/p90",
    "residual": "GA + log residual",
    "bca_residual": "GA + BCA residual",
    "surface": "GA + BW surface",
}


def load_infant_surface() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "expanded_infant_mortality_surface.parquet")


def load_fetal_surface() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "expanded_fetal_mortality_surface.parquet")


def load_period_infant_surface() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "expanded_period_infant_mortality_surface.parquet")


def load_growth_curve() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "expanded_growth_curve_fitted.parquet")


OUTCOME_SPECS = {
    "Cohort infant death": ("infant_deaths", "infant_denominator_births"),
    "Fetal death": ("fetal_deaths", "denominator_births_plus_fetal_deaths"),
}


def filtered_model_frame(df: pd.DataFrame, deaths_col: str, denom_col: str, min_denom: int = 50) -> pd.DataFrame:
    tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] >= min_denom)].copy()
    tmp = tmp[
        np.isfinite(tmp[deaths_col])
        & np.isfinite(tmp[denom_col])
        & np.isfinite(tmp["relative_residual"])
        & np.isfinite(tmp["bca_relative_residual"])
        & (tmp[deaths_col] >= 0)
        & (tmp[deaths_col] <= tmp[denom_col])
    ].copy()
    tmp["death_rate"] = tmp[deaths_col] / tmp[denom_col]
    return tmp


def design_matrix(df: pd.DataFrame, model_name: str) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["const"] = 1.0
    out["ga"] = df["ga_week"].astype(float)
    out["ga2"] = out["ga"] ** 2
    if model_name in {"percentile_zone", "residual", "bca_residual", "surface"}:
        out = pd.concat([out, pd.get_dummies(df["sex"], prefix="sex", drop_first=True, dtype=float)], axis=1)
    if model_name == "percentile_zone":
        out = pd.concat([out, pd.get_dummies(df["growth_zone"], prefix="zone", drop_first=True, dtype=float)], axis=1)
    elif model_name == "residual":
        out["relative_residual"] = df["relative_residual"].astype(float)
        out["abs_relative_residual"] = df["abs_relative_residual"].astype(float)
    elif model_name == "bca_residual":
        out["bca_relative_residual"] = df["bca_relative_residual"].astype(float)
        out["bca_abs_relative_residual"] = df["bca_abs_relative_residual"].astype(float)
    elif model_name == "surface":
        wkg = df["weight_mid_g"].astype(float) / 1000.0
        out["weight_kg"] = wkg
        out["weight_kg2"] = wkg**2
        out["ga_x_weight"] = out["ga"] * wkg
    return out.astype(float)


def weighted_auc_from_cells(y_rate: np.ndarray, denom: np.ndarray, score: np.ndarray) -> float:
    y_rate = np.asarray(y_rate, dtype=float)
    denom = np.asarray(denom, dtype=float)
    score = np.asarray(score, dtype=float)
    pos = y_rate * denom
    neg = denom - pos
    mask = np.isfinite(pos) & np.isfinite(neg) & np.isfinite(score) & (denom > 0)
    pos, neg, score = pos[mask], neg[mask], score[mask]
    total_pos, total_neg = pos.sum(), neg.sum()
    if total_pos <= 0 or total_neg <= 0:
        return np.nan
    order = np.argsort(score)
    pos, neg, score = pos[order], neg[order], score[order]
    auc_pairs = 0.0
    cum_neg = 0.0
    i = 0
    while i < len(score):
        j = i + 1
        while j < len(score) and score[j] == score[i]:
            j += 1
        pos_g = pos[i:j].sum()
        neg_g = neg[i:j].sum()
        auc_pairs += pos_g * (cum_neg + 0.5 * neg_g)
        cum_neg += neg_g
        i = j
    return float(auc_pairs / (total_pos * total_neg))


def fit_grouped_binomial(train: pd.DataFrame, denom_col: str, model_name: str) -> tuple[sm.GLM, pd.DataFrame]:
    x = design_matrix(train, model_name)
    y = train["death_rate"].to_numpy(float)
    fit = sm.GLM(y, x, family=sm.families.Binomial(), var_weights=train[denom_col].to_numpy(float)).fit(maxiter=100)
    return fit, x


def predict_on(fit: sm.GLM, x_train_cols: pd.Index, valid: pd.DataFrame, model_name: str) -> np.ndarray:
    x_valid = design_matrix(valid, model_name).reindex(columns=x_train_cols, fill_value=0.0)
    return np.asarray(np.clip(fit.predict(x_valid), 1e-12, 1 - 1e-12), dtype=float)


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _latex_escape(text: object) -> str:
    return (
        str(text)
        .replace("\\", "\\textbackslash{}")
        .replace("&", "\\&")
        .replace("%", "\\%")
        .replace("$", "\\$")
        .replace("#", "\\#")
        .replace("_", "\\_")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("~", "\\textasciitilde{}")
        .replace("^", "\\textasciicircum{}")
    )


def _fmt(value: object, float_format: str) -> str:
    if isinstance(value, float):
        if not np.isfinite(value):
            return "--"
        return _latex_escape(float_format % value)
    return _latex_escape(value)


def dataframe_to_longtable(df: pd.DataFrame, caption: str, label: str, float_format: str = "%.4f") -> str:
    cols = list(df.columns)
    align = "l" * len(cols)
    header = " & ".join(_latex_escape(c.replace("_", " ")) for c in cols) + " \\\\"
    lines = [
        "\\begin{longtable}{%s}" % align,
        "\\caption{%s}\\label{%s}\\\\" % (_latex_escape(caption), label),
        "\\toprule",
        header,
        "\\midrule",
        "\\endfirsthead",
        "\\toprule",
        header,
        "\\midrule",
        "\\endhead",
        "\\bottomrule",
        "\\endlastfoot",
    ]
    for _, row in df.iterrows():
        lines.append(" & ".join(_fmt(row[c], float_format) for c in cols) + " \\\\")
    lines.append("\\end{longtable}")
    return "\n".join(lines)


def write_table(
    df: pd.DataFrame,
    name: str,
    caption: str,
    label: str,
    float_format: str = "%.4f",
    also_app_data: str | None = None,
) -> None:
    """Write CSV (working copy), LaTeX (expanded + clean manuscript mirror)."""

    df.to_csv(TABLES / f"{name}.csv", index=False)
    latex = dataframe_to_longtable(df, caption, label, float_format=float_format)
    (LATEX_TABLES / f"{name}.tex").write_text(latex, encoding="utf-8")
    clean = name.replace("expanded_", "")
    (MANUSCRIPT_TABLES / f"{clean}.tex").write_text(latex, encoding="utf-8")
    if also_app_data:
        df.to_csv(APP_DATA / also_app_data, index=False)


def load_metrics() -> dict:
    if METRIC_STORE.exists():
        try:
            return json.loads(METRIC_STORE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def update_metrics(new_values: dict) -> dict:
    metrics = load_metrics()
    metrics.update({k: (float(v) if isinstance(v, (int, float, np.floating)) else v) for k, v in new_values.items()})
    METRIC_STORE.write_text(json.dumps(metrics, indent=2, sort_keys=True), encoding="utf-8")
    return metrics


def log_block(title: str) -> None:
    print(f"\n=== {title} ===")
