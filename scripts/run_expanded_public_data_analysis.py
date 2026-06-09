#!/usr/bin/env python3
"""Expanded public-data analysis for the BCA fetal-growth benchmark project.

The script intentionally works from public source files already present in the
project. It streams fixed-width NCHS ZIP members with /usr/bin/unzip so that the
multi-gigabyte raw files do not need to be expanded onto disk.
"""

from __future__ import annotations

import math
import re
import hashlib
import shutil
import subprocess
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import statsmodels.api as sm
from openpyxl import load_workbook
from pypdf import PdfReader
from scipy import optimize, special, stats


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
FIGURES = ROOT / "outputs" / "expanded_figures"
TABLES = ROOT / "outputs" / "expanded_tables"
LATEX_TABLES = ROOT / "manuscript" / "expanded_tables"
MANUSCRIPT_FIGURES = ROOT / "manuscript" / "figures"
MANUSCRIPT_TABLES = ROOT / "manuscript" / "tables"
PROVENANCE = ROOT / "docs" / "provenance"
CODEBOOK_TEXT = PROVENANCE / "extracted_codebooks"

for directory in (PROCESSED, FIGURES, TABLES, LATEX_TABLES, MANUSCRIPT_FIGURES, MANUSCRIPT_TABLES, PROVENANCE, CODEBOOK_TEXT):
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


BCA_LN2 = math.log(2.0)
BCA_WEIGHT_REF_G = 3500.0


@dataclass(frozen=True)
class BCAParameters:
    eta: float
    b: float
    c_weeks: float
    t0_weeks: float
    w_ref_g: float = BCA_WEIGHT_REF_G

    @property
    def a(self) -> float:
        return float(math.exp(-self.eta))

    def as_optimizer_vector(self) -> np.ndarray:
        return np.array([math.log(self.eta), math.log(self.b), math.log(self.c_weeks), self.t0_weeks], dtype=float)


def parameters_from_optimizer_vector(theta: np.ndarray, w_ref_g: float = BCA_WEIGHT_REF_G) -> BCAParameters:
    return BCAParameters(
        eta=float(math.exp(theta[0])),
        b=float(math.exp(theta[1])),
        c_weeks=float(math.exp(theta[2])),
        t0_weeks=float(theta[3]),
        w_ref_g=float(w_ref_g),
    )


def mitotic_fraction(n_star: np.ndarray | float, params: BCAParameters) -> np.ndarray:
    n = np.clip(np.asarray(n_star, dtype=float), 1e-9, None)
    return np.exp(-params.eta * np.power(n, params.b))


def growth_rate(n_star: np.ndarray | float, params: BCAParameters) -> np.ndarray:
    n = np.clip(np.asarray(n_star, dtype=float), 1e-9, None)
    return (BCA_LN2 / params.c_weeks) * n * mitotic_fraction(n, params)


def integrated_age_size(n_star: np.ndarray | float, params: BCAParameters, n_ref: float = 1.0) -> np.ndarray:
    n = np.clip(np.asarray(n_star, dtype=float), 1e-9, None)
    z = params.eta * np.power(n, params.b)
    z_ref = params.eta * (n_ref**params.b)
    with np.errstate(over="ignore", invalid="ignore"):
        value = params.t0_weeks + params.c_weeks / (params.b * BCA_LN2) * (special.expi(z) - special.expi(z_ref))
    return np.asarray(value, dtype=float)


def _fit_bca_residuals(theta: np.ndarray, n_obs: np.ndarray, ga_obs: np.ndarray, weights: np.ndarray) -> np.ndarray:
    params = parameters_from_optimizer_vector(theta)
    pred = integrated_age_size(n_obs, params)
    resid = (pred - ga_obs) * weights
    if not np.all(np.isfinite(resid)):
        return np.full_like(ga_obs, 1e6, dtype=float)
    return resid


def fit_bca_parameters(
    ga_week: np.ndarray,
    mean_weight_g: np.ndarray,
    births: np.ndarray,
    w_ref_g: float = BCA_WEIGHT_REF_G,
) -> BCAParameters:
    ga = np.asarray(ga_week, dtype=float)
    weights_g = np.asarray(mean_weight_g, dtype=float)
    counts = np.asarray(births, dtype=float)
    n_obs = np.clip(weights_g / w_ref_g, 1e-9, None)
    fit_weights = np.sqrt(np.clip(counts, 1, None) / np.nanmax(np.clip(counts, 1, None)))
    starts = [
        BCAParameters(eta=0.10, b=1.00, c_weeks=10.0, t0_weeks=39.0, w_ref_g=w_ref_g),
        BCAParameters(eta=0.25, b=1.00, c_weeks=15.0, t0_weeks=39.0, w_ref_g=w_ref_g),
        BCAParameters(eta=0.05, b=1.50, c_weeks=20.0, t0_weeks=39.0, w_ref_g=w_ref_g),
        BCAParameters(eta=0.50, b=0.75, c_weeks=8.0, t0_weeks=39.0, w_ref_g=w_ref_g),
        BCAParameters(eta=0.02, b=2.00, c_weeks=40.0, t0_weeks=39.0, w_ref_g=w_ref_g),
        BCAParameters(eta=0.01, b=5.00, c_weeks=80.0, t0_weeks=39.0, w_ref_g=w_ref_g),
    ]
    lower = np.array([math.log(1e-5), math.log(0.05), math.log(1e-3), 0.0], dtype=float)
    upper = np.array([math.log(20.0), math.log(10.0), math.log(1000.0), 80.0], dtype=float)
    best_result = None
    best_cost = math.inf
    for start in starts:
        try:
            result = optimize.least_squares(
                _fit_bca_residuals,
                start.as_optimizer_vector(),
                bounds=(lower, upper),
                args=(n_obs, ga, fit_weights),
                max_nfev=5000,
                xtol=1e-10,
                ftol=1e-10,
                gtol=1e-10,
            )
        except Exception:
            continue
        cost = float(np.sum(result.fun**2))
        if result.success and cost < best_cost:
            best_result = result
            best_cost = cost
    if best_result is None:
        raise RuntimeError("BCA parameter fit failed for all starting values.")
    return parameters_from_optimizer_vector(best_result.x, w_ref_g=w_ref_g)


def invert_age_to_n(ga_week: float, params: BCAParameters, n_min: float = 0.005, n_max: float = 2.5) -> float:
    def f(n_value: float) -> float:
        return float(integrated_age_size(n_value, params) - ga_week)

    lo = n_min
    hi = n_max
    f_lo = f(lo)
    f_hi = f(hi)
    while np.isfinite(f_hi) and f_hi < 0 and hi < 8:
        hi *= 1.5
        f_hi = f(hi)
    if np.isfinite(f_lo) and np.isfinite(f_hi) and f_lo == 0:
        return lo
    if np.isfinite(f_lo) and np.isfinite(f_hi) and f_hi == 0:
        return hi
    if np.isfinite(f_lo) and np.isfinite(f_hi) and f_lo * f_hi < 0:
        return float(optimize.brentq(f, lo, hi, maxiter=200))
    result = optimize.minimize_scalar(lambda n_value: abs(f(float(n_value))), bounds=(n_min, n_max), method="bounded")
    return float(result.x)


def predict_bca_weight(ga_week: np.ndarray, params: BCAParameters) -> np.ndarray:
    ga = np.asarray(ga_week, dtype=float)
    n_pred = np.array([invert_age_to_n(float(g), params) for g in ga], dtype=float)
    return n_pred * params.w_ref_g


PERCENTILE_Z = {
    "p03": stats.norm.ppf(0.03),
    "p05": stats.norm.ppf(0.05),
    "p10": stats.norm.ppf(0.10),
    "p50": stats.norm.ppf(0.50),
    "p90": stats.norm.ppf(0.90),
    "p95": stats.norm.ppf(0.95),
    "p97": stats.norm.ppf(0.97),
}


def run_text(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def zip_members(path: Path) -> list[str]:
    return run_text(["unzip", "-Z1", str(path)]).splitlines()


def unzip_lines(zip_path: Path, member: str):
    # Most NCHS archives use Deflate64, which the system unzip streams well.
    # The 2017 linked birth-infant death archive uses a newer PKZip method
    # that this unzip cannot stream, so bsdtar is used only for that archive.
    if zip_path.name == "2017PE2016CO.zip":
        cmd = ["bsdtar", "-xOf", str(zip_path), member]
    else:
        cmd = ["unzip", "-p", str(zip_path), member]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            yield line.rstrip(b"\r\n")
    finally:
        proc.stdout.close()
        proc.wait()


def first_member(zip_path: Path) -> str:
    members = zip_members(zip_path)
    if not members:
        raise RuntimeError(f"No members in {zip_path}")
    return members[0]


def current_link_member(zip_path: Path, year: int, kind: str) -> str:
    members = [m for m in zip_members(zip_path) if kind in m]
    prefixes = (f"VS{year}LINK", f"VS{str(year)[2:]}LINK")
    current = [m for m in members if m.startswith(prefixes)]
    if len(current) != 1:
        raise RuntimeError(f"Could not identify current {kind} member for {year}: {members}")
    return current[0]


def optional_link_member(zip_path: Path, year: int, kind: str) -> str | None:
    members = [m for m in zip_members(zip_path) if kind in m]
    prefixes = (f"VS{year}LINK", f"VS{str(year)[2:]}LINK")
    matches = [m for m in members if m.startswith(prefixes)]
    if not matches:
        return None
    if len(matches) != 1:
        raise RuntimeError(f"Could not identify {kind} member for {year}: {members}")
    return matches[0]


def bfield(line: bytes, start: int, end: int | None = None) -> bytes:
    if end is None:
        end = start
    return line[start - 1 : end].strip()


def bint(line: bytes, start: int, end: int, missing: set[int] | None = None) -> int | None:
    raw = bfield(line, start, end)
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    if missing and value in missing:
        return None
    return value


def bfloat(line: bytes, start: int, end: int) -> float | None:
    raw = bfield(line, start, end)
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def bchar(line: bytes, pos: int) -> str:
    raw = bfield(line, pos, pos)
    return raw.decode("ascii", errors="ignore") if raw else "Unknown"


def weight_band_100(weight_g: int | None) -> int | None:
    if weight_g is None or weight_g <= 0:
        return None
    return int(weight_g // 100 * 100)


def maternal_age_group(age: int | None) -> str:
    if age is None:
        return "Unknown"
    if age < 20:
        return "<20"
    if age <= 24:
        return "20-24"
    if age <= 29:
        return "25-29"
    if age <= 34:
        return "30-34"
    if age <= 39:
        return "35-39"
    return "40+"


def race_hisp_label(code: str) -> str:
    return {
        "1": "NH White",
        "2": "NH Black",
        "3": "NH AIAN",
        "4": "NH Asian",
        "5": "NH NHOPI",
        "6": "NH multirace",
        "7": "Hispanic",
        "8": "Other",
        "9": "Unknown",
    }.get(code, "Unknown")


def bmi_label(code: str) -> str:
    return {
        "1": "Underweight",
        "2": "Normal",
        "3": "Overweight",
        "4": "Obese I",
        "5": "Obese II",
        "6": "Obese III",
        "9": "Unknown",
    }.get(code, "Unknown")


def yes_no_label(value: str) -> str:
    return {"Y": "Yes", "N": "No", "U": "Unknown", "X": "Not applicable", " ": "Unknown"}.get(value, "Unknown")


def prenatal_label(code: str) -> str:
    return {
        "1": "1st-3rd month",
        "2": "4th-6th month",
        "3": "7th-final month",
        "4": "No prenatal care",
        "5": "Unknown",
        "9": "Unknown",
    }.get(code, "Unknown")


def wt_gain_label(code: str) -> str:
    return {
        "1": "<11 lb",
        "2": "11-20 lb",
        "3": "21-30 lb",
        "4": "31-40 lb",
        "5": "41-98 lb",
        "9": "Unknown",
    }.get(code, "Unknown")


def sex_label(code: str) -> str:
    return {"M": "Male", "F": "Female"}.get(code, "Unknown")


def diabetes_label(pregest: str, gest: str) -> str:
    if pregest == "Y":
        return "Pregestational diabetes"
    if gest == "Y":
        return "Gestational diabetes"
    if pregest == "N" and gest == "N":
        return "No diabetes"
    return "Unknown diabetes"


def hypertension_label(pre: str, gest: str, eclampsia: str = "N") -> str:
    if pre == "Y":
        return "Prep pregnancy hypertension"
    if gest == "Y":
        return "Gestational hypertension"
    if eclampsia == "Y":
        return "Eclampsia"
    if pre == "N" and gest == "N" and eclampsia in {"N", "Unknown"}:
        return "No hypertension"
    return "Unknown hypertension"


def natality_covariates(line: bytes) -> dict[str, str]:
    age = bint(line, 75, 76, {99})
    return {
        "sex": sex_label(bchar(line, 475)),
        "race_hisp": race_hisp_label(bchar(line, 117)),
        "maternal_age_group": maternal_age_group(age),
        "bmi_group": bmi_label(bchar(line, 287)),
        "smoking": yes_no_label(bchar(line, 269)),
        "diabetes": diabetes_label(bchar(line, 313), bchar(line, 314)),
        "hypertension": hypertension_label(bchar(line, 315), bchar(line, 316), bchar(line, 317)),
        "prenatal_care": prenatal_label(bchar(line, 227)),
        "weight_gain": wt_gain_label(bchar(line, 306)),
    }


def fetal_covariates(line: bytes) -> dict[str, str]:
    age = bint(line, 86, 87, {99})
    return {
        "sex": sex_label(bchar(line, 316)),
        "race_hisp": race_hisp_label(bchar(line, 144)),
        "maternal_age_group": maternal_age_group(age),
        "bmi_group": bmi_label(bchar(line, 249)),
        "smoking": yes_no_label(bchar(line, 238)),
        "diabetes": diabetes_label(bchar(line, 257), bchar(line, 258)),
        "hypertension": hypertension_label(bchar(line, 259), bchar(line, 260), bchar(line, 261)),
    }


def cov_rows(counter: Counter, value_col: str) -> pd.DataFrame:
    rows = []
    for (year, covariate, level), value in counter.items():
        rows.append({"year": year, "covariate": covariate, "level": level, value_col: value})
    return pd.DataFrame(rows)


def parse_natality_record(line: bytes) -> tuple[int | None, str, int | None, int | None, int | None, dict[str, str]]:
    sex = sex_label(bchar(line, 475))
    ga = bint(line, 499, 500, {99})
    weight = bint(line, 504, 507, {9999})
    plurality = bint(line, 454, 454, {9})
    return plurality, sex, ga, weight, weight_band_100(weight), natality_covariates(line)


def parse_linked_record(line: bytes) -> tuple[int | None, str, int | None, int | None, int | None, dict[str, str], float, int | None, str]:
    plurality, sex, ga, weight, band, cov = parse_linked_birth_record(line)
    recwt = bfloat(line, 1377, 1384)
    if recwt is None:
        recwt = 1.0
    aged = bint(line, 1356, 1358, {999})
    cause = bfield(line, 1373, 1375).decode("ascii", errors="ignore") or "Unknown"
    return plurality, sex, ga, weight, band, cov, recwt, aged, cause


def parse_linked_birth_record(line: bytes) -> tuple[int | None, str, int | None, int | None, int | None, dict[str, str]]:
    sex = sex_label(bchar(line, 475))
    ga = bint(line, 499, 500, {99})
    weight = bint(line, 512, 515, {9999})
    plurality = bint(line, 454, 454, {9})
    return plurality, sex, ga, weight, weight_band_100(weight), natality_covariates(line)


def parse_fetal_record(line: bytes) -> tuple[int | None, str, int | None, int | None, int | None, dict[str, str], str]:
    sex = sex_label(bchar(line, 316))
    ga = bint(line, 340, 341, {99})
    weight = bint(line, 349, 352, {9999})
    plurality = bint(line, 301, 301, {9})
    cause = bfield(line, 2603, 2607).decode("ascii", errors="ignore") or "Unknown"
    return plurality, sex, ga, weight, weight_band_100(weight), fetal_covariates(line), cause


def parse_record_level_sources(force: bool = False) -> dict[str, pd.DataFrame]:
    out_paths = {
        "natality_core": PROCESSED / "expanded_nchs_natality_core.parquet",
        "natality_cov": PROCESSED / "expanded_nchs_natality_covariates.parquet",
        "linked_denominator_core": PROCESSED / "expanded_nchs_linked_denominator_core.parquet",
        "linked_infant_deaths_core": PROCESSED / "expanded_nchs_linked_infant_deaths_core.parquet",
        "linked_infant_deaths_cov": PROCESSED / "expanded_nchs_linked_infant_deaths_covariates.parquet",
        "linked_infant_deaths_age": PROCESSED / "expanded_nchs_linked_infant_deaths_age.parquet",
        "linked_infant_deaths_causes": PROCESSED / "expanded_nchs_linked_infant_deaths_causes.parquet",
        "fetal_core": PROCESSED / "expanded_nchs_fetal_deaths_core.parquet",
        "fetal_cov": PROCESSED / "expanded_nchs_fetal_deaths_covariates.parquet",
        "fetal_causes": PROCESSED / "expanded_nchs_fetal_deaths_causes.parquet",
        "source_record_counts": PROCESSED / "expanded_source_record_counts.parquet",
    }
    if not force and all(p.exists() for p in out_paths.values()):
        return {name: pd.read_parquet(path) for name, path in out_paths.items()}

    natality_core: Counter = Counter()
    natality_cov: Counter = Counter()
    linked_den_core: Counter = Counter()
    infant_core: Counter = Counter()
    infant_cov: Counter = Counter()
    infant_age: Counter = Counter()
    infant_causes: Counter = Counter()
    fetal_core: Counter = Counter()
    fetal_cov: Counter = Counter()
    fetal_causes: Counter = Counter()
    source_counts = []

    for zip_path in sorted((RAW / "nchs_natality" / "us_data").glob("Nat*us.zip")):
        year = int(re.search(r"Nat(\d{4})", zip_path.name).group(1))
        member = first_member(zip_path)
        total = singleton = analyzable = 0
        for line in unzip_lines(zip_path, member):
            total += 1
            plurality, sex, ga, _weight, band, cov = parse_natality_record(line)
            if plurality == 1:
                singleton += 1
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                analyzable += 1
                natality_core[(year, sex, ga, band)] += 1
                for covariate, level in cov.items():
                    natality_cov[(year, covariate, level)] += 1
        source_counts.append(
            {
                "source": "NCHS natality",
                "year": year,
                "zip_file": zip_path.name,
                "member": member,
                "records": total,
                "singleton_records": singleton,
                "analysis_records": analyzable,
            }
        )
        print(f"Parsed natality {year}: {total:,} records")

    for zip_path in sorted((RAW / "nchs_linked_birth_infant_death" / "us_data").glob("*PE*CO.zip")):
        year = int(zip_path.name[:4])
        den_member = current_link_member(zip_path, year, "USDENPUB")
        num_member = current_link_member(zip_path, year, "USNUMPUB")

        den_total = den_singleton = den_analyzable = 0
        for line in unzip_lines(zip_path, den_member):
            den_total += 1
            plurality, sex, ga, _weight, band, _cov = parse_linked_birth_record(line)
            if plurality == 1:
                den_singleton += 1
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                den_analyzable += 1
                linked_den_core[(year, sex, ga, band)] += 1
        source_counts.append(
            {
                "source": "NCHS linked denominator",
                "year": year,
                "zip_file": zip_path.name,
                "member": den_member,
                "records": den_total,
                "singleton_records": den_singleton,
                "analysis_records": den_analyzable,
            }
        )
        print(f"Parsed linked denominator {year}: {den_total:,} records")

        num_total = num_singleton = num_analyzable = 0
        for line in unzip_lines(zip_path, num_member):
            num_total += 1
            plurality, sex, ga, _weight, band, cov, recwt, aged, cause = parse_linked_record(line)
            if plurality == 1:
                num_singleton += 1
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                num_analyzable += 1
                infant_core[(year, sex, ga, band)] += recwt
                age_group = "Unknown"
                if aged is not None:
                    if aged <= 6:
                        age_group = "Early neonatal (0-6 d)"
                    elif aged <= 27:
                        age_group = "Late neonatal (7-27 d)"
                    else:
                        age_group = "Postneonatal (28-364 d)"
                infant_age[(year, age_group)] += recwt
                infant_causes[(year, cause)] += recwt
                for covariate, level in cov.items():
                    infant_cov[(year, covariate, level)] += recwt
        source_counts.append(
            {
                "source": "NCHS linked infant death numerator",
                "year": year,
                "zip_file": zip_path.name,
                "member": num_member,
                "records": num_total,
                "singleton_records": num_singleton,
                "analysis_records": num_analyzable,
            }
        )
        print(f"Parsed linked infant deaths {year}: {num_total:,} records")

    for zip_path in sorted((RAW / "nchs_fetal_death" / "us_data").glob("Fetal*US_COD.zip")):
        year = int(re.search(r"Fetal(\d{4})", zip_path.name).group(1))
        member = first_member(zip_path)
        total = singleton = analyzable = 0
        for line in unzip_lines(zip_path, member):
            total += 1
            plurality, sex, ga, _weight, band, cov, cause = parse_fetal_record(line)
            if plurality == 1:
                singleton += 1
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                analyzable += 1
                fetal_core[(year, sex, ga, band)] += 1
                fetal_causes[(year, cause)] += 1
                for covariate, level in cov.items():
                    fetal_cov[(year, covariate, level)] += 1
        source_counts.append(
            {
                "source": "NCHS fetal death",
                "year": year,
                "zip_file": zip_path.name,
                "member": member,
                "records": total,
                "singleton_records": singleton,
                "analysis_records": analyzable,
            }
        )
        print(f"Parsed fetal deaths {year}: {total:,} records")

    def core_df(counter: Counter, value_col: str) -> pd.DataFrame:
        rows = [
            {"year": y, "sex": s, "ga_week": ga, "weight_band_g": bw, value_col: value}
            for (y, s, ga, bw), value in counter.items()
        ]
        return pd.DataFrame(rows)

    frames = {
        "natality_core": core_df(natality_core, "births"),
        "natality_cov": cov_rows(natality_cov, "births"),
        "linked_denominator_core": core_df(linked_den_core, "linked_denominator_births"),
        "linked_infant_deaths_core": core_df(infant_core, "infant_deaths_weighted"),
        "linked_infant_deaths_cov": cov_rows(infant_cov, "infant_deaths_weighted"),
        "linked_infant_deaths_age": pd.DataFrame(
            [{"year": y, "age_at_death_group": age, "infant_deaths_weighted": value} for (y, age), value in infant_age.items()]
        ),
        "linked_infant_deaths_causes": pd.DataFrame(
            [{"year": y, "ucodr130": cause, "infant_deaths_weighted": value} for (y, cause), value in infant_causes.items()]
        ),
        "fetal_core": core_df(fetal_core, "fetal_deaths"),
        "fetal_cov": cov_rows(fetal_cov, "fetal_deaths"),
        "fetal_causes": pd.DataFrame(
            [{"year": y, "iicod": cause, "fetal_deaths": value} for (y, cause), value in fetal_causes.items()]
        ),
        "source_record_counts": pd.DataFrame(source_counts),
    }
    for name, frame in frames.items():
        frame.to_parquet(out_paths[name], index=False)
    return frames


def parse_cohort_linked_sources(force: bool = False) -> dict[str, pd.DataFrame]:
    """Create birth-cohort linked infant-death cells from combined NCHS linked ZIPs.

    The NCHS period/cohort linked archives include a denominator file for the
    birth cohort year and numerator files for deaths occurring in the birth
    year and following year. Per the linked-file guide, cohort analyses do not
    apply RECWT; the cohort deaths are unweighted linked deaths.
    """

    out_paths = {
        "cohort_denominator_core": PROCESSED / "expanded_nchs_cohort_denominator_core.parquet",
        "cohort_denominator_cov": PROCESSED / "expanded_nchs_cohort_denominator_covariates.parquet",
        "cohort_infant_deaths_core": PROCESSED / "expanded_nchs_cohort_infant_deaths_core.parquet",
        "cohort_infant_deaths_cov": PROCESSED / "expanded_nchs_cohort_infant_deaths_covariates.parquet",
        "cohort_infant_deaths_age": PROCESSED / "expanded_nchs_cohort_infant_deaths_age.parquet",
        "cohort_infant_deaths_causes": PROCESSED / "expanded_nchs_cohort_infant_deaths_causes.parquet",
        "cohort_source_record_counts": PROCESSED / "expanded_cohort_source_record_counts.parquet",
    }
    if not force and all(p.exists() for p in out_paths.values()):
        return {name: pd.read_parquet(path) for name, path in out_paths.items()}

    den_core: Counter = Counter()
    den_cov: Counter = Counter()
    death_core: Counter = Counter()
    death_cov: Counter = Counter()
    death_age: Counter = Counter()
    death_causes: Counter = Counter()
    source_counts = []

    for zip_path in sorted((RAW / "nchs_linked_birth_infant_death" / "us_data").glob("*PE*CO.zip")):
        match = re.match(r"(\d{4})PE(\d{4})CO", zip_path.name)
        if not match:
            continue
        period_year = int(match.group(1))
        cohort_year = int(match.group(2))
        den_member = optional_link_member(zip_path, cohort_year, "USDENPUB")
        if den_member is None:
            continue

        den_total = den_resident = den_singleton = den_analyzable = 0
        for line in unzip_lines(zip_path, den_member):
            den_total += 1
            restatus = bint(line, 104, 104)
            if restatus is None or restatus >= 4:
                continue
            den_resident += 1
            plurality, sex, ga, _weight, band, cov = parse_linked_birth_record(line)
            if plurality == 1:
                den_singleton += 1
            if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                den_analyzable += 1
                den_core[(cohort_year, sex, ga, band)] += 1
                for covariate, level in cov.items():
                    den_cov[(cohort_year, covariate, level)] += 1
        source_counts.append(
            {
                "source": "NCHS cohort linked denominator",
                "year": cohort_year,
                "zip_file": zip_path.name,
                "member": den_member,
                "records": den_total,
                "resident_records": den_resident,
                "singleton_records": den_singleton,
                "analysis_records": den_analyzable,
                "period_year": period_year,
            }
        )
        print(f"Parsed cohort linked denominator {cohort_year}: {den_total:,} records")

        for death_year in [cohort_year, cohort_year + 1]:
            num_member = optional_link_member(zip_path, death_year, "USNUMPUB")
            if num_member is None:
                continue
            num_total = num_cohort = num_singleton = num_analyzable = 0
            for line in unzip_lines(zip_path, num_member):
                num_total += 1
                dob_year = bint(line, 9, 12)
                restatus = bint(line, 104, 104)
                if dob_year != cohort_year or restatus is None or restatus >= 4:
                    continue
                num_cohort += 1
                plurality, sex, ga, _weight, band, cov, _recwt, aged, cause = parse_linked_record(line)
                if plurality == 1:
                    num_singleton += 1
                if plurality == 1 and sex in {"Male", "Female"} and ga is not None and band is not None:
                    num_analyzable += 1
                    death_core[(cohort_year, sex, ga, band)] += 1
                    age_group = "Unknown"
                    if aged is not None:
                        if aged <= 6:
                            age_group = "Early neonatal (0-6 d)"
                        elif aged <= 27:
                            age_group = "Late neonatal (7-27 d)"
                        else:
                            age_group = "Postneonatal (28-364 d)"
                    death_age[(cohort_year, age_group)] += 1
                    death_causes[(cohort_year, cause)] += 1
                    for covariate, level in cov.items():
                        death_cov[(cohort_year, covariate, level)] += 1
            source_counts.append(
                {
                    "source": "NCHS cohort infant death numerator",
                    "year": cohort_year,
                    "zip_file": zip_path.name,
                    "member": num_member,
                    "records": num_total,
                    "resident_records": num_cohort,
                    "singleton_records": num_singleton,
                    "analysis_records": num_analyzable,
                    "period_year": period_year,
                }
            )
            print(f"Parsed cohort infant deaths born {cohort_year} from death year {death_year}: {num_total:,} records")

    def core_df(counter: Counter, value_col: str) -> pd.DataFrame:
        rows = [
            {"year": y, "sex": s, "ga_week": ga, "weight_band_g": bw, value_col: value}
            for (y, s, ga, bw), value in counter.items()
        ]
        return pd.DataFrame(rows)

    frames = {
        "cohort_denominator_core": core_df(den_core, "cohort_denominator_births"),
        "cohort_denominator_cov": cov_rows(den_cov, "cohort_denominator_births"),
        "cohort_infant_deaths_core": core_df(death_core, "cohort_infant_deaths"),
        "cohort_infant_deaths_cov": cov_rows(death_cov, "cohort_infant_deaths"),
        "cohort_infant_deaths_age": pd.DataFrame(
            [{"year": y, "age_at_death_group": age, "cohort_infant_deaths": value} for (y, age), value in death_age.items()]
        ),
        "cohort_infant_deaths_causes": pd.DataFrame(
            [{"year": y, "ucodr130": cause, "cohort_infant_deaths": value} for (y, cause), value in death_causes.items()]
        ),
        "cohort_source_record_counts": pd.DataFrame(source_counts),
    }
    for name, frame in frames.items():
        frame.to_parquet(out_paths[name], index=False)
    return frames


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


def growth_summary(natality_core: pd.DataFrame) -> pd.DataFrame:
    rows = []
    df = natality_core[(natality_core["ga_week"].between(17, 47)) & (natality_core["births"] > 0)].copy()
    df["weight_mid_g"] = df["weight_band_g"] + 50
    for (sex, ga), g in df.groupby(["sex", "ga_week"], observed=True):
        vals = g["weight_mid_g"].to_numpy(float)
        weights = g["births"].to_numpy(float)
        q01, q03, q05, q10, q25, q50, q75, q90, q95, q97, q99 = weighted_quantile(
            vals, weights, [0.01, 0.03, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.97, 0.99]
        )
        mean = float(np.average(vals, weights=weights))
        sd = float(np.sqrt(np.average((vals - mean) ** 2, weights=weights)))
        rows.append(
            {
                "sex": sex,
                "ga_week": ga,
                "births": int(weights.sum()),
                "mean_weight_g": mean,
                "sd_weight_g": sd,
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
    return pd.DataFrame(rows).sort_values(["sex", "ga_week"])


def fit_growth_curves(growth: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    pred_rows = []
    fit_rows = []
    for sex, g in growth.groupby("sex", observed=True):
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
            {
                "model_family": "Log-cubic baseline",
                "sex": sex,
                "n_ga_points": len(fit),
                "births_in_fit": int(fit["births"].sum()),
                "rmse_g": rmse,
                "mape_percent": mape,
                "log_r2": r2,
                "bca_a": np.nan,
                "bca_eta": np.nan,
                "bca_b": np.nan,
                "bca_c_weeks": np.nan,
                "bca_t0_weeks": np.nan,
                "bca_w_ref_g": np.nan,
                "coefficients": "; ".join(f"{c:.8g}" for c in coeff),
            }
        )
        bca_params = fit_bca_parameters(
            fit["ga_week"].to_numpy(float),
            fit["mean_weight_g"].to_numpy(float),
            fit["births"].to_numpy(float),
            w_ref_g=BCA_WEIGHT_REF_G,
        )
        bca_pred = predict_bca_weight(fit["ga_week"].to_numpy(float), bca_params)
        bca_rmse = float(np.sqrt(np.average((fit["mean_weight_g"] - bca_pred) ** 2, weights=fit["births"])))
        bca_mape = float(np.average(np.abs(fit["mean_weight_g"] - bca_pred) / fit["mean_weight_g"], weights=fit["births"]) * 100)
        bca_yhat = np.log(np.clip(bca_pred, 1e-9, None))
        bca_ss_res = float(np.sum((y - bca_yhat) ** 2))
        bca_r2 = 1 - bca_ss_res / ss_tot if ss_tot else np.nan
        fit_rows.append(
            {
                "model_family": "BCA proxy equation",
                "sex": sex,
                "n_ga_points": len(fit),
                "births_in_fit": int(fit["births"].sum()),
                "rmse_g": bca_rmse,
                "mape_percent": bca_mape,
                "log_r2": bca_r2,
                "bca_a": bca_params.a,
                "bca_eta": bca_params.eta,
                "bca_b": bca_params.b,
                "bca_c_weeks": bca_params.c_weeks,
                "bca_t0_weeks": bca_params.t0_weeks,
                "bca_w_ref_g": bca_params.w_ref_g,
                "coefficients": "",
            }
        )
        tmp = g.copy()
        tmp["expected_weight_g"] = np.exp(np.polyval(coeff, tmp["ga_week"].to_numpy(float)))
        tmp["expected_minus_mean_g"] = tmp["expected_weight_g"] - tmp["mean_weight_g"]
        tmp["bca_expected_weight_g"] = predict_bca_weight(tmp["ga_week"].to_numpy(float), bca_params)
        tmp["bca_expected_minus_mean_g"] = tmp["bca_expected_weight_g"] - tmp["mean_weight_g"]
        pred_rows.append(tmp)
    return pd.concat(pred_rows, ignore_index=True), pd.DataFrame(fit_rows)


def add_growth_metrics(core: pd.DataFrame, curve: pd.DataFrame, count_col: str) -> pd.DataFrame:
    df = core.copy()
    df["weight_mid_g"] = df["weight_band_g"] + 50
    keep = ["sex", "ga_week", "expected_weight_g", "bca_expected_weight_g", "p10_g", "p50_g", "p90_g"]
    out = df.merge(curve[keep], on=["sex", "ga_week"], how="left")
    out["relative_residual"] = (out["weight_mid_g"] - out["expected_weight_g"]) / out["expected_weight_g"]
    out["abs_relative_residual"] = out["relative_residual"].abs()
    out["bca_relative_residual"] = (out["weight_mid_g"] - out["bca_expected_weight_g"]) / out["bca_expected_weight_g"]
    out["bca_abs_relative_residual"] = out["bca_relative_residual"].abs()
    out["growth_zone"] = np.select(
        [out["weight_mid_g"] < out["p10_g"], out["weight_mid_g"] > out["p90_g"]],
        ["Below empirical p10", "Above empirical p90"],
        default="Empirical p10-p90",
    )
    out = out[out[count_col].fillna(0) > 0].copy()
    return out


def build_risk_surfaces(frames: dict[str, pd.DataFrame], curve: pd.DataFrame) -> dict[str, pd.DataFrame]:
    natality = add_growth_metrics(frames["natality_core"], curve, "births")
    natality["natality_births"] = natality["births"]
    linked_denominator = add_growth_metrics(frames["linked_denominator_core"], curve, "linked_denominator_births")
    linked_denominator["infant_denominator_births"] = linked_denominator["linked_denominator_births"]
    period_infant = frames["linked_infant_deaths_core"]
    cohort_denominator = add_growth_metrics(frames["cohort_denominator_core"], curve, "cohort_denominator_births")
    cohort_denominator["infant_denominator_births"] = cohort_denominator["cohort_denominator_births"]
    cohort_infant = frames["cohort_infant_deaths_core"]
    fetal = frames["fetal_core"]

    period_infant_surface = linked_denominator[linked_denominator["year"].between(2017, 2024)].merge(
        period_infant, on=["year", "sex", "ga_week", "weight_band_g"], how="left"
    )
    period_infant_surface["infant_deaths_weighted"] = period_infant_surface["infant_deaths_weighted"].fillna(0)
    period_infant_surface["period_infant_denominator_births"] = period_infant_surface["infant_denominator_births"]
    period_infant_surface["period_infant_deaths_weighted"] = period_infant_surface["infant_deaths_weighted"]
    period_infant_surface["period_infant_mortality_per_1000"] = (
        period_infant_surface["period_infant_deaths_weighted"] / period_infant_surface["period_infant_denominator_births"] * 1000
    )

    infant_surface = cohort_denominator[cohort_denominator["year"].between(2016, 2023)].merge(
        cohort_infant, on=["year", "sex", "ga_week", "weight_band_g"], how="left"
    )
    infant_surface["cohort_infant_deaths"] = infant_surface["cohort_infant_deaths"].fillna(0)
    infant_surface["infant_deaths"] = infant_surface["cohort_infant_deaths"]
    infant_surface["infant_mortality_per_1000"] = (
        infant_surface["infant_deaths"] / infant_surface["infant_denominator_births"] * 1000
    )

    fetal_surface = natality[natality["year"].between(2016, 2024)].merge(
        fetal[fetal["year"].between(2016, 2024)], on=["year", "sex", "ga_week", "weight_band_g"], how="outer"
    )
    for col in ["births", "natality_births", "fetal_deaths"]:
        fetal_surface[col] = fetal_surface[col].fillna(0)
    fetal_surface["denominator_births_plus_fetal_deaths"] = fetal_surface["natality_births"] + fetal_surface["fetal_deaths"]
    missing_metric = fetal_surface["expected_weight_g"].isna()
    if missing_metric.any():
        fetal_surface.loc[missing_metric, "weight_mid_g"] = fetal_surface.loc[missing_metric, "weight_band_g"] + 50
        fetal_surface = fetal_surface.drop(
            columns=[
                "expected_weight_g",
                "bca_expected_weight_g",
                "p10_g",
                "p50_g",
                "p90_g",
                "relative_residual",
                "abs_relative_residual",
                "bca_relative_residual",
                "bca_abs_relative_residual",
                "growth_zone",
            ],
            errors="ignore",
        )
        fetal_surface = add_growth_metrics(fetal_surface, curve, "denominator_births_plus_fetal_deaths")
    fetal_surface["fetal_mortality_per_1000"] = (
        fetal_surface["fetal_deaths"] / fetal_surface["denominator_births_plus_fetal_deaths"].replace({0: np.nan}) * 1000
    )

    natality.to_parquet(PROCESSED / "expanded_natality_with_growth_metrics.parquet", index=False)
    linked_denominator.to_parquet(PROCESSED / "expanded_linked_denominator_with_growth_metrics.parquet", index=False)
    cohort_denominator.to_parquet(PROCESSED / "expanded_cohort_denominator_with_growth_metrics.parquet", index=False)
    period_infant_surface.to_parquet(PROCESSED / "expanded_period_infant_mortality_surface.parquet", index=False)
    infant_surface.to_parquet(PROCESSED / "expanded_infant_mortality_surface.parquet", index=False)
    fetal_surface.to_parquet(PROCESSED / "expanded_fetal_mortality_surface.parquet", index=False)
    return {
        "natality_metrics": natality,
        "linked_denominator_metrics": linked_denominator,
        "cohort_denominator_metrics": cohort_denominator,
        "period_infant_surface": period_infant_surface,
        "infant_surface": infant_surface,
        "fetal_surface": fetal_surface,
    }


def write_requested_processed_csvs(growth_curve: pd.DataFrame, surfaces: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Write clean, model-ready CSV exports for sharing and downstream review."""

    growth_cols = [
        "sex",
        "ga_week",
        "births",
        "mean_weight_g",
        "sd_weight_g",
        "p03_g",
        "p05_g",
        "p10_g",
        "p50_g",
        "p90_g",
        "p95_g",
        "p97_g",
        "expected_weight_g",
        "expected_minus_mean_g",
        "bca_expected_weight_g",
        "bca_expected_minus_mean_g",
    ]
    growth_curve[[c for c in growth_cols if c in growth_curve.columns]].to_csv(
        PROCESSED / "sex_specific_ga_mean_birthweight.csv",
        index=False,
    )

    infant = surfaces["infant_surface"]
    period_infant = surfaces["period_infant_surface"]
    fetal = surfaces["fetal_surface"]
    infant_keep = [
        "year",
        "sex",
        "ga_week",
        "weight_band_g",
        "weight_mid_g",
        "cohort_denominator_births",
        "infant_denominator_births",
        "cohort_infant_deaths",
        "infant_deaths",
        "infant_mortality_per_1000",
        "expected_weight_g",
        "bca_expected_weight_g",
        "relative_residual",
        "abs_relative_residual",
        "bca_relative_residual",
        "bca_abs_relative_residual",
        "growth_zone",
        "p10_g",
        "p50_g",
        "p90_g",
    ]
    period_keep = [
        "year",
        "sex",
        "ga_week",
        "weight_band_g",
        "linked_denominator_births",
        "period_infant_denominator_births",
        "period_infant_deaths_weighted",
        "period_infant_mortality_per_1000",
    ]
    fetal_keep = [
        "year",
        "sex",
        "ga_week",
        "weight_band_g",
        "natality_births",
        "fetal_deaths",
        "denominator_births_plus_fetal_deaths",
        "fetal_mortality_per_1000",
    ]
    cells = infant[[c for c in infant_keep if c in infant.columns]].merge(
        fetal[[c for c in fetal_keep if c in fetal.columns]],
        on=["year", "sex", "ga_week", "weight_band_g"],
        how="outer",
        validate="one_to_one",
    )
    cells = cells.merge(
        period_infant[[c for c in period_keep if c in period_infant.columns]],
        on=["year", "sex", "ga_week", "weight_band_g"],
        how="outer",
        validate="one_to_one",
    )
    if "weight_mid_g" not in cells.columns:
        cells["weight_mid_g"] = cells["weight_band_g"] + 50
    else:
        cells["weight_mid_g"] = cells["weight_mid_g"].fillna(cells["weight_band_g"] + 50)

    cells["live_birth_growth_zone"] = cells["growth_zone"]
    threshold_cols = [
        "sex",
        "ga_week",
        "p10_g",
        "p50_g",
        "p90_g",
        "expected_weight_g",
        "bca_expected_weight_g",
    ]
    thresholds = growth_curve[[c for c in threshold_cols if c in growth_curve.columns]].drop_duplicates(["sex", "ga_week"])
    cells = cells.merge(thresholds, on=["sex", "ga_week"], how="left", suffixes=("", "_from_curve"))
    for col in ["p10_g", "p50_g", "p90_g", "expected_weight_g", "bca_expected_weight_g"]:
        curve_col = f"{col}_from_curve"
        if curve_col in cells.columns:
            cells[col] = cells[col].fillna(cells[curve_col])
            cells = cells.drop(columns=[curve_col])
    cells["relative_residual"] = cells["relative_residual"].fillna(
        (cells["weight_mid_g"] - cells["expected_weight_g"]) / cells["expected_weight_g"]
    )
    cells["abs_relative_residual"] = cells["abs_relative_residual"].fillna(cells["relative_residual"].abs())
    cells["bca_relative_residual"] = cells["bca_relative_residual"].fillna(
        (cells["weight_mid_g"] - cells["bca_expected_weight_g"]) / cells["bca_expected_weight_g"]
    )
    cells["bca_abs_relative_residual"] = cells["bca_abs_relative_residual"].fillna(cells["bca_relative_residual"].abs())
    cells["fetal_delivery_weight_zone"] = np.select(
        [cells["weight_mid_g"] < cells["p10_g"], cells["weight_mid_g"] > cells["p90_g"]],
        ["Below empirical p10", "Above empirical p90"],
        default="Empirical p10-p90",
    )
    missing_threshold = cells[["p10_g", "p90_g"]].isna().any(axis=1)
    cells.loc[missing_threshold, "fetal_delivery_weight_zone"] = np.nan
    cells["growth_zone"] = cells["growth_zone"].fillna(cells["fetal_delivery_weight_zone"])
    cells["in_growth_zone_summary_range"] = cells["ga_week"].between(24, 42)
    cells["in_infant_model_comparison_range"] = cells["ga_week"].between(24, 42) & (
        cells["infant_denominator_births"].fillna(0) >= 50
    )
    cells["in_fetal_model_comparison_range"] = cells["ga_week"].between(24, 42) & (
        cells["denominator_births_plus_fetal_deaths"].fillna(0) >= 50
    )
    cells["in_model_comparison_range"] = cells["in_infant_model_comparison_range"] | cells["in_fetal_model_comparison_range"]
    ordered_cols = [
        "year",
        "sex",
        "ga_week",
        "weight_band_g",
        "weight_mid_g",
        "natality_births",
        "cohort_denominator_births",
        "linked_denominator_births",
        "infant_denominator_births",
        "cohort_infant_deaths",
        "infant_deaths",
        "infant_mortality_per_1000",
        "period_infant_denominator_births",
        "period_infant_deaths_weighted",
        "period_infant_mortality_per_1000",
        "fetal_deaths",
        "denominator_births_plus_fetal_deaths",
        "fetal_mortality_per_1000",
        "expected_weight_g",
        "bca_expected_weight_g",
        "relative_residual",
        "abs_relative_residual",
        "bca_relative_residual",
        "bca_abs_relative_residual",
        "growth_zone",
        "live_birth_growth_zone",
        "fetal_delivery_weight_zone",
        "p10_g",
        "p50_g",
        "p90_g",
        "in_growth_zone_summary_range",
        "in_infant_model_comparison_range",
        "in_fetal_model_comparison_range",
        "in_model_comparison_range",
    ]
    cells = cells[[c for c in ordered_cols if c in cells.columns]].sort_values(["year", "sex", "ga_week", "weight_band_g"])
    cells.to_csv(
        PROCESSED / "model_ready_ga_weight_sex_cells.csv",
        index=False,
    )
    return cells


def summarize_zone_risk(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        (
            "Cohort infant death",
            infant_surface,
            "infant_deaths",
            "infant_denominator_births",
            "infant_mortality_per_1000",
        ),
        ("Fetal death", fetal_surface, "fetal_deaths", "denominator_births_plus_fetal_deaths", "fetal_mortality_per_1000"),
    ]
    for outcome, df, deaths_col, denom_col, rate_col in specs:
        tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] > 0)].copy()
        grouped = tmp.groupby("growth_zone", observed=True).agg(
            deaths=(deaths_col, "sum"), denominator=(denom_col, "sum")
        )
        grouped["rate_per_1000"] = grouped["deaths"] / grouped["denominator"] * 1000
        ref = grouped.loc["Empirical p10-p90", "rate_per_1000"] if "Empirical p10-p90" in grouped.index else np.nan
        ref_deaths = grouped.loc["Empirical p10-p90", "deaths"] if "Empirical p10-p90" in grouped.index else np.nan
        ref_denominator = grouped.loc["Empirical p10-p90", "denominator"] if "Empirical p10-p90" in grouped.index else np.nan
        for _, row in grouped.reset_index().iterrows():
            rr = row["rate_per_1000"] / ref if ref else np.nan
            if (
                row["growth_zone"] != "Empirical p10-p90"
                and np.isfinite(rr)
                and row["deaths"] > 0
                and ref_deaths > 0
                and row["denominator"] > 0
                and ref_denominator > 0
            ):
                se_log_rr = np.sqrt(
                    max(0.0, 1 / row["deaths"] - 1 / row["denominator"] + 1 / ref_deaths - 1 / ref_denominator)
                )
                rr_ci_lower = float(np.exp(np.log(rr) - 1.96 * se_log_rr))
                rr_ci_upper = float(np.exp(np.log(rr) + 1.96 * se_log_rr))
            elif row["growth_zone"] == "Empirical p10-p90":
                rr_ci_lower = 1.0
                rr_ci_upper = 1.0
            else:
                rr_ci_lower = np.nan
                rr_ci_upper = np.nan
            rows.append(
                {
                    "outcome": outcome,
                    "growth_zone": row["growth_zone"],
                    "deaths": row["deaths"],
                    "denominator": row["denominator"],
                    "rate_per_1000": row["rate_per_1000"],
                    "rate_ratio_vs_p10_p90": rr,
                    "rr_95ci_lower": rr_ci_lower,
                    "rr_95ci_upper": rr_ci_upper,
                }
            )
    return pd.DataFrame(rows)


def infant_period_weight_sensitivity(infant_surface: pd.DataFrame) -> pd.DataFrame:
    if "infant_deaths_weighted" not in infant_surface.columns:
        return pd.DataFrame()
    rows = []
    specs = [
        ("Period-linked weighted sensitivity table", infant_surface),
        (
            "Exclude weighted deaths > linked denominator births",
            infant_surface[infant_surface["infant_deaths_weighted"] <= infant_surface["infant_denominator_births"]],
        ),
    ]
    for scenario, df in specs:
        tmp = df[(df["ga_week"].between(24, 42)) & (df["infant_denominator_births"] > 0)].copy()
        grouped = tmp.groupby("growth_zone", observed=True).agg(
            deaths=("infant_deaths_weighted", "sum"),
            denominator=("infant_denominator_births", "sum"),
            cells=("infant_denominator_births", "size"),
        )
        grouped["rate_per_1000"] = grouped["deaths"] / grouped["denominator"] * 1000
        ref = grouped.loc["Empirical p10-p90", "rate_per_1000"] if "Empirical p10-p90" in grouped.index else np.nan
        for _, row in grouped.reset_index().iterrows():
            rows.append(
                {
                    "scenario": scenario,
                    "growth_zone": row["growth_zone"],
                    "cells": row["cells"],
                    "deaths": row["deaths"],
                    "denominator": row["denominator"],
                    "rate_per_1000": row["rate_per_1000"],
                    "rate_ratio_vs_p10_p90": row["rate_per_1000"] / ref if ref else np.nan,
                }
            )
    return pd.DataFrame(rows)


def summarize_residual_bins(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    bins = [-np.inf, -0.5, -0.3, -0.2, -0.1, 0.1, 0.2, 0.3, 0.5, np.inf]
    labels = ["<-50%", "-50 to -30%", "-30 to -20%", "-20 to -10%", "-10 to +10%", "+10 to +20%", "+20 to +30%", "+30 to +50%", ">+50%"]
    rows = []
    specs = [
        ("Cohort infant death", infant_surface, "infant_deaths", "infant_denominator_births"),
        ("Fetal death", fetal_surface, "fetal_deaths", "denominator_births_plus_fetal_deaths"),
    ]
    for outcome, df, deaths_col, denom_col in specs:
        tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] > 0)].copy()
        tmp["residual_bin"] = pd.cut(tmp["relative_residual"], bins=bins, labels=labels)
        grouped = tmp.groupby("residual_bin", observed=True).agg(deaths=(deaths_col, "sum"), denominator=(denom_col, "sum"))
        grouped["rate_per_1000"] = grouped["deaths"] / grouped["denominator"] * 1000
        grouped = grouped.reset_index()
        grouped.insert(0, "outcome", outcome)
        rows.append(grouped)
    return pd.concat(rows, ignore_index=True)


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
    return float(cov / np.sqrt(vx * vy)) if vx > 0 and vy > 0 else np.nan


def correlation_table(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        ("Cohort infant death", infant_surface, "infant_mortality_per_1000", "infant_denominator_births"),
        ("Fetal death", fetal_surface, "fetal_mortality_per_1000", "denominator_births_plus_fetal_deaths"),
    ]
    for outcome, df, rate_col, weight_col in specs:
        tmp = df[(df["ga_week"].between(24, 42)) & (df[weight_col] > 0) & np.isfinite(df[rate_col])].copy()
        for metric in [
            "relative_residual",
            "abs_relative_residual",
            "bca_relative_residual",
            "bca_abs_relative_residual",
            "weight_mid_g",
        ]:
            rows.append(
                {
                    "outcome": outcome,
                    "metric": metric,
                    "n_cells": len(tmp),
                    "pearson": stats.pearsonr(tmp[metric], tmp[rate_col]).statistic if len(tmp) > 2 else np.nan,
                    "spearman": stats.spearmanr(tmp[metric], tmp[rate_col]).statistic if len(tmp) > 2 else np.nan,
                    "weighted_pearson": weighted_corr(tmp[metric], tmp[rate_col], tmp[weight_col]),
                }
            )
    return pd.DataFrame(rows)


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


def design_matrix(df: pd.DataFrame, model_name: str, include_year: bool = False) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["const"] = 1.0
    out["ga"] = df["ga_week"].astype(float)
    out["ga2"] = out["ga"] ** 2
    if include_year:
        out = pd.concat([out, pd.get_dummies(df["year"].astype(int), prefix="year", drop_first=True, dtype=float)], axis=1)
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


def fit_grouped_binomial_model(
    df: pd.DataFrame,
    deaths_col: str,
    denom_col: str,
    model_name: str,
    include_year: bool = False,
) -> tuple[sm.GLM, pd.DataFrame]:
    x = design_matrix(df, model_name, include_year=include_year)
    y = df["death_rate"].to_numpy(float)
    fit = sm.GLM(y, x, family=sm.families.Binomial(), var_weights=df[denom_col].to_numpy(float)).fit(maxiter=100)
    return fit, x


def model_performance_row(
    outcome: str,
    model_label: str,
    tmp: pd.DataFrame,
    deaths_col: str,
    denom_col: str,
    fit: sm.GLM,
    x: pd.DataFrame,
    include_year: bool = False,
) -> dict[str, float | str]:
    pred = np.asarray(np.clip(fit.predict(x), 1e-12, 1 - 1e-12), dtype=float)
    denom = tmp[denom_col].to_numpy(float)
    y = tmp["death_rate"].to_numpy(float)
    return {
        "outcome": outcome,
        "model": model_label,
        "year_fixed_effects": "Yes" if include_year else "No",
        "n_cells": len(tmp),
        "events": float(tmp[deaths_col].sum()),
        "denominator": float(tmp[denom_col].sum()),
        "aic": float(fit.aic),
        "brier": float(np.average((y - pred) ** 2, weights=denom)),
        "weighted_auc": weighted_auc_from_cells(y, denom, pred),
        "pseudo_r2_deviance": float(1 - fit.deviance / fit.null_deviance) if fit.null_deviance else np.nan,
    }


def model_comparison(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        ("Cohort infant death", infant_surface, "infant_deaths", "infant_denominator_births"),
        ("Fetal death", fetal_surface, "fetal_deaths", "denominator_births_plus_fetal_deaths"),
    ]
    labels = {
        "ga_only": "GA only",
        "percentile_zone": "GA + p10/p90",
        "residual": "GA + log residual",
        "bca_residual": "GA + BCA residual",
        "surface": "GA + BW surface",
    }
    for outcome, df, deaths_col, denom_col in specs:
        tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] >= 50)].copy()
        tmp = tmp[
            np.isfinite(tmp[deaths_col])
            & np.isfinite(tmp[denom_col])
            & np.isfinite(tmp["relative_residual"])
            & np.isfinite(tmp["bca_relative_residual"])
            & (tmp[deaths_col] >= 0)
            & (tmp[deaths_col] <= tmp[denom_col])
        ].copy()
        tmp["death_rate"] = tmp[deaths_col] / tmp[denom_col]
        for model_name in ["ga_only", "percentile_zone", "residual", "bca_residual", "surface"]:
            try:
                fit, x = fit_grouped_binomial_model(tmp, deaths_col, denom_col, model_name)
                rows.append(model_performance_row(outcome, labels[model_name], tmp, deaths_col, denom_col, fit, x))
            except Exception as exc:
                rows.append(
                    {
                        "outcome": outcome,
                        "model": labels[model_name],
                        "year_fixed_effects": "No",
                        "n_cells": len(tmp),
                        "events": float(tmp[deaths_col].sum()),
                        "denominator": float(tmp[denom_col].sum()),
                        "aic": np.nan,
                        "brier": np.nan,
                        "weighted_auc": np.nan,
                        "pseudo_r2_deviance": np.nan,
                        "error": str(exc)[:120],
                    }
                )
    return pd.DataFrame(rows)


def year_fixed_effect_sensitivity(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        ("Cohort infant death", infant_surface, "infant_deaths", "infant_denominator_births"),
        ("Fetal death", fetal_surface, "fetal_deaths", "denominator_births_plus_fetal_deaths"),
    ]
    for outcome, df, deaths_col, denom_col in specs:
        tmp = filtered_model_frame(df, deaths_col, denom_col)
        for model_name in MODEL_ORDER:
            try:
                fit, x = fit_grouped_binomial_model(tmp, deaths_col, denom_col, model_name, include_year=True)
                rows.append(
                    model_performance_row(
                        outcome,
                        f"{MODEL_LABELS[model_name]} + year FE",
                        tmp,
                        deaths_col,
                        denom_col,
                        fit,
                        x,
                        include_year=True,
                    )
                )
            except Exception as exc:
                rows.append(
                    {
                        "outcome": outcome,
                        "model": f"{MODEL_LABELS[model_name]} + year FE",
                        "year_fixed_effects": "Yes",
                        "n_cells": len(tmp),
                        "events": float(tmp[deaths_col].sum()),
                        "denominator": float(tmp[denom_col].sum()),
                        "aic": np.nan,
                        "brier": np.nan,
                        "weighted_auc": np.nan,
                        "pseudo_r2_deviance": np.nan,
                        "error": str(exc)[:120],
                    }
                )
    return pd.DataFrame(rows)


MODEL_ORDER = ["ga_only", "percentile_zone", "residual", "bca_residual", "surface"]
MODEL_LABELS = {
    "ga_only": "GA only",
    "percentile_zone": "GA + p10/p90",
    "residual": "GA + log residual",
    "bca_residual": "GA + BCA residual",
    "surface": "GA + BW surface",
}


def filtered_model_frame(df: pd.DataFrame, deaths_col: str, denom_col: str) -> pd.DataFrame:
    tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] >= 50)].copy()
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


def temporal_validation_from_surfaces(
    infant_surface: pd.DataFrame,
    fetal_surface: pd.DataFrame,
    validation_design: str,
) -> pd.DataFrame:
    rows = []
    specs = [
        (
            "Cohort infant death",
            infant_surface,
            "infant_deaths",
            "infant_denominator_births",
            list(range(2016, 2021)),
            [2021, 2022, 2023],
        ),
        (
            "Fetal death",
            fetal_surface,
            "fetal_deaths",
            "denominator_births_plus_fetal_deaths",
            list(range(2016, 2022)),
            [2022, 2023, 2024],
        ),
    ]
    for outcome, df, deaths_col, denom_col, train_years, validation_years in specs:
        tmp = filtered_model_frame(df, deaths_col, denom_col)
        train = tmp[tmp["year"].isin(train_years)].copy()
        valid = tmp[tmp["year"].isin(validation_years)].copy()
        for model_name in MODEL_ORDER:
            x_train = design_matrix(train, model_name)
            x_valid = design_matrix(valid, model_name).reindex(columns=x_train.columns, fill_value=0.0)
            y_train = train["death_rate"].to_numpy(float)
            try:
                fit = sm.GLM(
                    y_train,
                    x_train,
                    family=sm.families.Binomial(),
                    var_weights=train[denom_col].to_numpy(float),
                ).fit(maxiter=100)
                pred = np.asarray(np.clip(fit.predict(x_valid), 1e-12, 1 - 1e-12), dtype=float)
                y_valid = valid["death_rate"].to_numpy(float)
                denominator = valid[denom_col].to_numpy(float)
                brier = float(np.average((y_valid - pred) ** 2, weights=denominator))
                auc = weighted_auc_from_cells(y_valid, denominator, pred)
                neg2ll = float(-2 * np.sum(denominator * (y_valid * np.log(pred) + (1 - y_valid) * np.log(1 - pred))))
                rows.append(
                    {
                        "validation_design": validation_design,
                        "outcome": outcome,
                        "model": MODEL_LABELS[model_name],
                        "train_years": f"{min(train_years)}-{max(train_years)}",
                        "validation_years": f"{min(validation_years)}-{max(validation_years)}",
                        "train_cells": len(train),
                        "validation_cells": len(valid),
                        "train_events": float(train[deaths_col].sum()),
                        "validation_events": float(valid[deaths_col].sum()),
                        "validation_denominator": float(valid[denom_col].sum()),
                        "validation_brier": brier,
                        "validation_weighted_auc": auc,
                        "validation_neg2_log_likelihood": neg2ll,
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "validation_design": validation_design,
                        "outcome": outcome,
                        "model": MODEL_LABELS[model_name],
                        "train_years": f"{min(train_years)}-{max(train_years)}",
                        "validation_years": f"{min(validation_years)}-{max(validation_years)}",
                        "train_cells": len(train),
                        "validation_cells": len(valid),
                        "train_events": float(train[deaths_col].sum()),
                        "validation_events": float(valid[deaths_col].sum()),
                        "validation_denominator": float(valid[denom_col].sum()),
                        "validation_brier": np.nan,
                        "validation_weighted_auc": np.nan,
                        "validation_neg2_log_likelihood": np.nan,
                        "error": str(exc)[:120],
                    }
                )
    return pd.DataFrame(rows)


def temporal_validation(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    return temporal_validation_from_surfaces(infant_surface, fetal_surface, "Primary all-year expected-size curves")


def weighted_decile(score: np.ndarray, weight: np.ndarray, n_bins: int = 10) -> np.ndarray:
    score = np.asarray(score, dtype=float)
    weight = np.asarray(weight, dtype=float)
    out = np.full(len(score), np.nan)
    mask = np.isfinite(score) & np.isfinite(weight) & (weight > 0)
    if mask.sum() == 0:
        return out
    idx = np.where(mask)[0]
    order = idx[np.argsort(score[mask], kind="mergesort")]
    cumulative = np.cumsum(weight[order]) / weight[order].sum()
    out[order] = np.clip(np.ceil(cumulative * n_bins), 1, n_bins)
    return out


def temporal_calibration_table(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        (
            "Cohort infant death",
            infant_surface,
            "infant_deaths",
            "infant_denominator_births",
            list(range(2016, 2021)),
            [2021, 2022, 2023],
        ),
        (
            "Fetal death",
            fetal_surface,
            "fetal_deaths",
            "denominator_births_plus_fetal_deaths",
            list(range(2016, 2022)),
            [2022, 2023, 2024],
        ),
    ]
    for outcome, df, deaths_col, denom_col, train_years, validation_years in specs:
        tmp = filtered_model_frame(df, deaths_col, denom_col)
        train = tmp[tmp["year"].isin(train_years)].copy()
        valid = tmp[tmp["year"].isin(validation_years)].copy()
        for model_name in ["residual", "bca_residual", "surface"]:
            try:
                fit, x_train = fit_grouped_binomial_model(train, deaths_col, denom_col, model_name)
                x_valid = design_matrix(valid, model_name).reindex(columns=x_train.columns, fill_value=0.0)
                pred = np.asarray(np.clip(fit.predict(x_valid), 1e-12, 1 - 1e-12), dtype=float)
                eval_df = valid.copy()
                eval_df["predicted_risk"] = pred
                eval_df["expected_events"] = pred * eval_df[denom_col].to_numpy(float)
                eval_df["calibration_decile"] = weighted_decile(pred, eval_df[denom_col].to_numpy(float))
                grouped = (
                    eval_df.groupby("calibration_decile", observed=True)
                    .agg(
                        cells=(denom_col, "size"),
                        observed_events=(deaths_col, "sum"),
                        expected_events=("expected_events", "sum"),
                        denominator=(denom_col, "sum"),
                    )
                    .reset_index()
                )
                grouped["observed_rate_per_1000"] = grouped["observed_events"] / grouped["denominator"] * 1000
                grouped["predicted_rate_per_1000"] = grouped["expected_events"] / grouped["denominator"] * 1000
                grouped["observed_expected_ratio"] = grouped["observed_events"] / grouped["expected_events"].replace({0: np.nan})
                grouped.insert(0, "model", MODEL_LABELS[model_name])
                grouped.insert(0, "outcome", outcome)
                grouped.insert(0, "validation_design", f"{min(train_years)}-{max(train_years)} train; {min(validation_years)}-{max(validation_years)} validation")
                rows.append(grouped)
            except Exception as exc:
                rows.append(
                    pd.DataFrame(
                        [
                            {
                                "validation_design": f"{min(train_years)}-{max(train_years)} train; {min(validation_years)}-{max(validation_years)} validation",
                                "outcome": outcome,
                                "model": MODEL_LABELS[model_name],
                                "calibration_decile": np.nan,
                                "cells": np.nan,
                                "observed_events": np.nan,
                                "expected_events": np.nan,
                                "denominator": np.nan,
                                "observed_rate_per_1000": np.nan,
                                "predicted_rate_per_1000": np.nan,
                                "observed_expected_ratio": np.nan,
                                "error": str(exc)[:120],
                            }
                        ]
                    )
                )
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def leave_one_year_out_validation(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        ("Cohort infant death", infant_surface, "infant_deaths", "infant_denominator_births", list(range(2016, 2024))),
        ("Fetal death", fetal_surface, "fetal_deaths", "denominator_births_plus_fetal_deaths", list(range(2016, 2025))),
    ]
    for outcome, df, deaths_col, denom_col, years in specs:
        tmp = filtered_model_frame(df, deaths_col, denom_col)
        for validation_year in years:
            train = tmp[tmp["year"] != validation_year].copy()
            valid = tmp[tmp["year"] == validation_year].copy()
            if train.empty or valid.empty:
                continue
            for model_name in MODEL_ORDER:
                try:
                    x_train = design_matrix(train, model_name)
                    x_valid = design_matrix(valid, model_name).reindex(columns=x_train.columns, fill_value=0.0)
                    fit = sm.GLM(
                        train["death_rate"].to_numpy(float),
                        x_train,
                        family=sm.families.Binomial(),
                        var_weights=train[denom_col].to_numpy(float),
                    ).fit(maxiter=100)
                    pred = np.asarray(np.clip(fit.predict(x_valid), 1e-12, 1 - 1e-12), dtype=float)
                    y_valid = valid["death_rate"].to_numpy(float)
                    denominator = valid[denom_col].to_numpy(float)
                    rows.append(
                        {
                            "outcome": outcome,
                            "model": MODEL_LABELS[model_name],
                            "validation_year": validation_year,
                            "train_years": f"{min(train['year'])}-{max(train['year'])} except {validation_year}",
                            "validation_cells": len(valid),
                            "validation_events": float(valid[deaths_col].sum()),
                            "validation_denominator": float(valid[denom_col].sum()),
                            "validation_brier": float(np.average((y_valid - pred) ** 2, weights=denominator)),
                            "validation_weighted_auc": weighted_auc_from_cells(y_valid, denominator, pred),
                            "validation_neg2_log_likelihood": float(
                                -2 * np.sum(denominator * (y_valid * np.log(pred) + (1 - y_valid) * np.log(1 - pred)))
                            ),
                        }
                    )
                except Exception as exc:
                    rows.append(
                        {
                            "outcome": outcome,
                            "model": MODEL_LABELS[model_name],
                            "validation_year": validation_year,
                            "train_years": f"{min(train['year'])}-{max(train['year'])} except {validation_year}",
                            "validation_cells": len(valid),
                            "validation_events": float(valid[deaths_col].sum()),
                            "validation_denominator": float(valid[denom_col].sum()),
                            "validation_brier": np.nan,
                            "validation_weighted_auc": np.nan,
                            "validation_neg2_log_likelihood": np.nan,
                            "error": str(exc)[:120],
                        }
                    )
    return pd.DataFrame(rows)


def temporal_decision_curve_table(infant_surface: pd.DataFrame, fetal_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    thresholds = [0.001, 0.0025, 0.005, 0.01, 0.02]
    specs = [
        (
            "Cohort infant death",
            infant_surface,
            "infant_deaths",
            "infant_denominator_births",
            list(range(2016, 2021)),
            [2021, 2022, 2023],
        ),
        (
            "Fetal death",
            fetal_surface,
            "fetal_deaths",
            "denominator_births_plus_fetal_deaths",
            list(range(2016, 2022)),
            [2022, 2023, 2024],
        ),
    ]
    for outcome, df, deaths_col, denom_col, train_years, validation_years in specs:
        tmp = filtered_model_frame(df, deaths_col, denom_col)
        train = tmp[tmp["year"].isin(train_years)].copy()
        valid = tmp[tmp["year"].isin(validation_years)].copy()
        denominator = valid[denom_col].to_numpy(float)
        y_rate = valid["death_rate"].to_numpy(float)
        events = y_rate * denominator
        none_nb = 0.0
        for model_name in ["percentile_zone", "residual", "bca_residual", "surface"]:
            try:
                fit, x_train = fit_grouped_binomial_model(train, deaths_col, denom_col, model_name)
                x_valid = design_matrix(valid, model_name).reindex(columns=x_train.columns, fill_value=0.0)
                pred = np.asarray(np.clip(fit.predict(x_valid), 1e-12, 1 - 1e-12), dtype=float)
                for threshold in thresholds:
                    positive = pred >= threshold
                    tp = float(events[positive].sum())
                    fp = float((denominator[positive] - events[positive]).sum())
                    n = float(denominator.sum())
                    nb = tp / n - fp / n * (threshold / (1 - threshold))
                    treat_all = float(events.sum()) / n - float((denominator - events).sum()) / n * (threshold / (1 - threshold))
                    rows.append(
                        {
                            "outcome": outcome,
                            "model": MODEL_LABELS[model_name],
                            "threshold_per_1000": threshold * 1000,
                            "validation_years": f"{min(validation_years)}-{max(validation_years)}",
                            "flagged_denominator": float(denominator[positive].sum()),
                            "observed_events_flagged": tp,
                            "net_benefit": nb,
                            "net_benefit_minus_treat_all": nb - treat_all,
                            "net_benefit_minus_treat_none": nb - none_nb,
                        }
                    )
            except Exception as exc:
                rows.append(
                    {
                        "outcome": outcome,
                        "model": MODEL_LABELS[model_name],
                        "threshold_per_1000": np.nan,
                        "validation_years": f"{min(validation_years)}-{max(validation_years)}",
                        "flagged_denominator": np.nan,
                        "observed_events_flagged": np.nan,
                        "net_benefit": np.nan,
                        "net_benefit_minus_treat_all": np.nan,
                        "net_benefit_minus_treat_none": np.nan,
                        "error": str(exc)[:120],
                    }
                )
    return pd.DataFrame(rows)


def infant_endpoint_comparison(cohort_surface: pd.DataFrame, period_surface: pd.DataFrame) -> pd.DataFrame:
    rows = []
    specs = [
        ("Birth-cohort linked primary", cohort_surface, "infant_deaths", "infant_denominator_births", "2016-2023 cohorts"),
        ("Period-linked weighted sensitivity", period_surface, "period_infant_deaths_weighted", "period_infant_denominator_births", "2017-2024 periods"),
    ]
    for endpoint, df, deaths_col, denom_col, years in specs:
        tmp = df[(df["ga_week"].between(24, 42)) & (df[denom_col] > 0)].copy()
        grouped = tmp.groupby("growth_zone", observed=True).agg(
            deaths=(deaths_col, "sum"),
            denominator=(denom_col, "sum"),
            cells=(denom_col, "size"),
        )
        grouped["rate_per_1000"] = grouped["deaths"] / grouped["denominator"] * 1000
        ref = grouped.loc["Empirical p10-p90", "rate_per_1000"] if "Empirical p10-p90" in grouped.index else np.nan
        for _, row in grouped.reset_index().iterrows():
            rows.append(
                {
                    "endpoint": endpoint,
                    "years": years,
                    "growth_zone": row["growth_zone"],
                    "cells": row["cells"],
                    "deaths": row["deaths"],
                    "denominator": row["denominator"],
                    "rate_per_1000": row["rate_per_1000"],
                    "rate_ratio_vs_p10_p90": row["rate_per_1000"] / ref if ref else np.nan,
                }
            )
    return pd.DataFrame(rows)


def temporal_train_curve_sensitivity(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    designs = [
        (
            "Cohort infant death",
            list(range(2016, 2021)),
            [2021, 2022, 2023],
            "infant_deaths",
            "infant_denominator_births",
        ),
        (
            "Fetal death",
            list(range(2016, 2022)),
            [2022, 2023, 2024],
            "fetal_deaths",
            "denominator_births_plus_fetal_deaths",
        ),
    ]
    for outcome, train_years, validation_years, _deaths_col, _denom_col in designs:
        train_growth = growth_summary(frames["natality_core"][frames["natality_core"]["year"].isin(train_years)])
        train_curve, _fit = fit_growth_curves(train_growth)
        natality = add_growth_metrics(frames["natality_core"], train_curve, "births")
        natality["natality_births"] = natality["births"]
        cohort_denominator = add_growth_metrics(frames["cohort_denominator_core"], train_curve, "cohort_denominator_births")
        cohort_denominator["infant_denominator_births"] = cohort_denominator["cohort_denominator_births"]

        infant_surface = cohort_denominator[cohort_denominator["year"].between(2016, 2023)].merge(
            frames["cohort_infant_deaths_core"],
            on=["year", "sex", "ga_week", "weight_band_g"],
            how="left",
        )
        infant_surface["cohort_infant_deaths"] = infant_surface["cohort_infant_deaths"].fillna(0)
        infant_surface["infant_deaths"] = infant_surface["cohort_infant_deaths"]
        infant_surface["infant_mortality_per_1000"] = (
            infant_surface["infant_deaths"] / infant_surface["infant_denominator_births"] * 1000
        )

        fetal_surface = natality[natality["year"].between(2016, 2024)].merge(
            frames["fetal_core"][frames["fetal_core"]["year"].between(2016, 2024)],
            on=["year", "sex", "ga_week", "weight_band_g"],
            how="outer",
        )
        for col in ["births", "natality_births", "fetal_deaths"]:
            fetal_surface[col] = fetal_surface[col].fillna(0)
        fetal_surface["denominator_births_plus_fetal_deaths"] = fetal_surface["natality_births"] + fetal_surface["fetal_deaths"]
        missing_metric = fetal_surface["expected_weight_g"].isna()
        if missing_metric.any():
            fetal_surface.loc[missing_metric, "weight_mid_g"] = fetal_surface.loc[missing_metric, "weight_band_g"] + 50
            fetal_surface = fetal_surface.drop(
                columns=[
                    "expected_weight_g",
                    "bca_expected_weight_g",
                    "p10_g",
                    "p50_g",
                    "p90_g",
                    "relative_residual",
                    "abs_relative_residual",
                    "bca_relative_residual",
                    "bca_abs_relative_residual",
                    "growth_zone",
                ],
                errors="ignore",
            )
            fetal_surface = add_growth_metrics(fetal_surface, train_curve, "denominator_births_plus_fetal_deaths")
        fetal_surface["fetal_mortality_per_1000"] = (
            fetal_surface["fetal_deaths"] / fetal_surface["denominator_births_plus_fetal_deaths"].replace({0: np.nan}) * 1000
        )

        table = temporal_validation_from_surfaces(
            infant_surface,
            fetal_surface,
            f"{outcome} train-period expected-size curves",
        )
        rows.append(table[table["outcome"] == outcome])
    return pd.concat(rows, ignore_index=True)


def covariate_rates(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    births = frames["natality_cov"].copy()
    infant_den_cov = frames["cohort_denominator_cov"].copy()
    infant = frames["cohort_infant_deaths_cov"].copy()
    fetal = frames["fetal_cov"].copy()

    infant_den = (
        infant_den_cov[infant_den_cov["year"].between(2016, 2023)]
        .groupby(["covariate", "level"], observed=True)["cohort_denominator_births"]
        .sum()
        .reset_index()
    )
    infant_num = (
        infant[infant["year"].between(2016, 2023)]
        .groupby(["covariate", "level"], observed=True)["cohort_infant_deaths"]
        .sum()
        .reset_index()
    )
    infant_rates = infant_den.merge(infant_num, on=["covariate", "level"], how="left")
    infant_rates["cohort_infant_deaths"] = infant_rates["cohort_infant_deaths"].fillna(0)
    infant_rates["outcome"] = "Cohort infant death"
    infant_rates["deaths"] = infant_rates["cohort_infant_deaths"]
    infant_rates["denominator"] = infant_rates["cohort_denominator_births"]

    fetal_den_births = births[births["year"].between(2016, 2024)].groupby(["covariate", "level"], observed=True)["births"].sum().reset_index()
    fetal_num = fetal[fetal["year"].between(2016, 2024)].groupby(["covariate", "level"], observed=True)["fetal_deaths"].sum().reset_index()
    fetal_rates = fetal_den_births.merge(fetal_num, on=["covariate", "level"], how="outer")
    fetal_rates[["births", "fetal_deaths"]] = fetal_rates[["births", "fetal_deaths"]].fillna(0)
    fetal_rates["outcome"] = "Fetal death"
    fetal_rates["deaths"] = fetal_rates["fetal_deaths"]
    fetal_rates["denominator"] = fetal_rates["births"] + fetal_rates["fetal_deaths"]

    common = pd.concat(
        [
            infant_rates[["outcome", "covariate", "level", "deaths", "denominator"]],
            fetal_rates[["outcome", "covariate", "level", "deaths", "denominator"]],
        ],
        ignore_index=True,
    )
    common = common[common["denominator"] > 0].copy()
    common["rate_per_1000"] = common["deaths"] / common["denominator"] * 1000
    common["covariate_total_denominator"] = common.groupby(["outcome", "covariate"], observed=True)["denominator"].transform("sum")
    common["share_of_covariate_denominator"] = common["denominator"] / common["covariate_total_denominator"]

    ref_levels = {
        "sex": "Female",
        "race_hisp": "NH White",
        "maternal_age_group": "25-29",
        "bmi_group": "Normal",
        "smoking": "No",
        "diabetes": "No diabetes",
        "hypertension": "No hypertension",
        "prenatal_care": "1st-3rd month",
        "weight_gain": "21-30 lb",
    }
    refs = []
    for (outcome, cov), group in common.groupby(["outcome", "covariate"], observed=True):
        ref_level = ref_levels.get(cov)
        ref_rate = group.loc[group["level"] == ref_level, "rate_per_1000"]
        if ref_rate.empty:
            ref_rate = group.sort_values("denominator", ascending=False)["rate_per_1000"].head(1)
        ref_value = float(ref_rate.iloc[0]) if not ref_rate.empty else np.nan
        tmp = group.copy()
        tmp["reference_rate_per_1000"] = ref_value
        tmp["rate_ratio_vs_reference"] = tmp["rate_per_1000"] / ref_value if ref_value else np.nan
        refs.append(tmp)
    return pd.concat(refs, ignore_index=True)


def parse_who_standards() -> pd.DataFrame:
    path = RAW / "who" / "pmed.1002220.s007.xlsx"
    rows = []
    wb = load_workbook(path, read_only=True, data_only=True)
    for sheet in wb.sheetnames:
        ws = wb[sheet]
        header = [c for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
        percentiles = header[1:]
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[0] is None:
                continue
            ga = float(row[0])
            for p, value in zip(percentiles, row[1:]):
                if value is not None:
                    rows.append({"standard": "WHO", "measure": sheet.upper(), "ga_week": ga, "percentile": float(p), "value": float(value)})
    out = pd.DataFrame(rows)
    out.to_parquet(PROCESSED / "expanded_who_fetal_growth_long.parquet", index=False)
    return out


def parse_intergrowth_biometry() -> pd.DataFrame:
    files = {
        "AC": RAW / "intergrowth" / "grow_fetal-ct_ac_table.pdf",
        "BPD": RAW / "intergrowth" / "grow_fetal-ct_bpd_table.pdf",
        "FL": RAW / "intergrowth" / "grow_fetal-ct_fl_table.pdf",
        "HC": RAW / "intergrowth" / "grow_fetal-ct_hc_table.pdf",
        "OFD": RAW / "intergrowth" / "grow_fetal-ct_ofd_table.pdf",
    }
    rows = []
    for measure, path in files.items():
        text = PdfReader(str(path)).pages[0].extract_text() or ""
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) == 8 and parts[0].isdigit():
                ga = float(parts[0])
                vals = [float(x) for x in parts[1:]]
                for p, value in zip([3, 5, 10, 50, 90, 95, 97], vals):
                    rows.append({"standard": "INTERGROWTH-21st", "measure": measure, "ga_week": ga, "percentile": float(p), "value": value})
    out = pd.DataFrame(rows)
    out.to_parquet(PROCESSED / "expanded_intergrowth_biometry_long.parquet", index=False)
    return out


def intergrowth_efw_standards() -> pd.DataFrame:
    def mu(t: float) -> float:
        return -2.42272 + 1.86478 * t**0.5 - 1.93299e-5 * t**3

    def nu(t: float) -> float:
        return 9.43643 + 9.41579 * (t / 10) ** -2 - 83.54220 * math.log(t / 10) * (t / 10) ** -2

    def sigma(t: float) -> float:
        return 0.0193557 + 0.0310716 * (t / 10) ** -2 - 0.0657587 * math.log(t / 10) * (t / 10) ** -2

    def q(z: float, t: float) -> float:
        return math.exp(mu(t) * ((z * sigma(t) * nu(t) + 1) ** (1 / nu(t))))

    rows = []
    for ga in np.arange(18.0, 41.0001, 1.0):
        for label, z in PERCENTILE_Z.items():
            rows.append(
                {
                    "standard": "INTERGROWTH-21st Hadlock EFW",
                    "measure": "EFW",
                    "ga_week": ga,
                    "percentile": float(label[1:]),
                    "value": q(z, ga),
                }
            )
    out = pd.DataFrame(rows)
    out.to_parquet(PROCESSED / "expanded_intergrowth_efw_long.parquet", index=False)
    return out


def parse_nichd_percentile_range() -> pd.DataFrame:
    text_path = CODEBOOK_TEXT / "FGCalculatorPercentileRange.txt"
    if not text_path.exists():
        reader = PdfReader(str(RAW / "nichd" / "FGCalculatorPercentileRange.pdf"))
        text_path.write_text("\n".join(p.extract_text() or "" for p in reader.pages), encoding="utf-8")
    races = ["Non-Hispanic White", "Non-Hispanic Black", "Hispanic", "Asian & Pacific Islander"]
    percentiles = [3, 5, 10, 50, 90, 95, 97]
    rows = []
    for line in text_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not re.match(r"^\d+\.\d+\s+", line):
            continue
        for race in races:
            if race in line:
                ga_text, rest = line.split(" ", 1)
                rest = rest.split(race, 1)[1].strip()
                parts = rest.rsplit(" ", 7)
                if len(parts) == 8:
                    measure = parts[0].strip().replace(".", "")
                    values = [float(x) for x in parts[1:]]
                    for p, value in zip(percentiles, values):
                        rows.append(
                            {
                                "standard": "NICHD",
                                "race": race,
                                "measure": measure,
                                "ga_week": float(ga_text),
                                "percentile": float(p),
                                "value": value,
                            }
                        )
                break
    out = pd.DataFrame(rows)
    out.to_parquet(PROCESSED / "expanded_nichd_percentile_range_long.parquet", index=False)
    return out


def source_pdf_inventory() -> pd.DataFrame:
    rows = []
    pdf_dir = ROOT / "docs" / "source_pdfs"
    keywords = ["binary cellular", "fetal", "growth", "aging", "covid", "universal", "mitotic", "grantz"]
    for path in sorted(pdf_dir.glob("*.pdf")):
        try:
            reader = PdfReader(str(path))
            page_count = len(reader.pages)
            text = "\n".join((p.extract_text() or "")[:4000] for p in reader.pages[:10]).lower()
        except Exception:
            page_count = np.nan
            text = ""
        row = {"document": path.name, "pages": page_count}
        for keyword in keywords:
            row[f"keyword_{keyword.replace(' ', '_')}"] = text.count(keyword)
        rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(TABLES / "table_source_pdf_inventory.csv", index=False)
    return out


def wonder_exports_inventory() -> pd.DataFrame:
    specs = [
        ("CDC WONDER natality expanded", RAW / "cdc_wonder_exports" / "natality_expanded_2016_2024_ga_bw_sex_singletons.txt", "Births"),
        (
            "CDC WONDER linked birth-infant death expanded",
            RAW / "cdc_wonder_exports" / "linked_birth_infant_death_expanded_2017_2023_ga_bw_sex_singletons.txt",
            "Deaths",
        ),
        ("CDC WONDER fetal deaths expanded", RAW / "cdc_wonder_exports" / "fetal_deaths_expanded_2014_2024_ga_weight_sex_singletons.txt", "Fetal Deaths"),
    ]
    rows = []
    for name, path, count_col in specs:
        df = pd.read_csv(path, sep="\t")
        count_sum = np.nan
        if count_col in df.columns:
            count_sum = pd.to_numeric(df[count_col].astype(str).str.replace(",", "", regex=False).str.replace(r"\s*\(.*?\)", "", regex=True), errors="coerce").sum()
        rows.append(
            {
                "source_group": name,
                "local_file": str(path.relative_to(ROOT)),
                "raw_rows": len(df),
                "primary_count_column": count_col,
                "primary_count_sum": count_sum,
                "role_in_analysis": "stage-1 aggregate cross-check and reproducibility bridge",
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(TABLES / "expanded_table_wonder_export_inventory.csv", index=False)
    return out


def extract_reference_standards() -> dict[str, pd.DataFrame]:
    who = parse_who_standards()
    ig_bio = parse_intergrowth_biometry()
    ig_efw = intergrowth_efw_standards()
    nichd = parse_nichd_percentile_range()
    return {"who": who, "intergrowth_biometry": ig_bio, "intergrowth_efw": ig_efw, "nichd": nichd}


def standard_comparison_table(growth: pd.DataFrame, refs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    us = growth[(growth["sex"] == "Female") | (growth["sex"] == "Male")]
    us_mean = us.groupby("ga_week", observed=True).agg(us_birthweight_p10=("p10_g", "mean"), us_birthweight_p50=("p50_g", "mean"), us_birthweight_p90=("p90_g", "mean")).reset_index()
    who_efw = refs["who"][(refs["who"]["measure"] == "EFW") & refs["who"]["percentile"].isin([10, 50, 90])]
    who_wide = who_efw.pivot_table(index="ga_week", columns="percentile", values="value").reset_index().rename(columns={10.0: "who_efw_p10", 50.0: "who_efw_p50", 90.0: "who_efw_p90"})
    ig_efw = refs["intergrowth_efw"][refs["intergrowth_efw"]["percentile"].isin([10, 50, 90])]
    ig_wide = ig_efw.pivot_table(index="ga_week", columns="percentile", values="value").reset_index().rename(columns={10.0: "ig_efw_p10", 50.0: "ig_efw_p50", 90.0: "ig_efw_p90"})
    out = us_mean.merge(who_wide, on="ga_week", how="left").merge(ig_wide, on="ga_week", how="left")
    out = out[out["ga_week"].isin([24, 28, 32, 36, 40])].copy()
    for col in ["who_efw_p50", "ig_efw_p50"]:
        out[f"{col}_minus_us_birthweight_p50"] = out[col] - out["us_birthweight_p50"]
    return out


def biometry_standard_table(refs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    who = refs["who"].copy()
    ig = refs["intergrowth_biometry"].copy()
    nichd = refs["nichd"].copy()
    nichd = nichd[nichd["race"] == "Non-Hispanic White"].copy()
    combo = pd.concat(
        [
            who.assign(race="Global"),
            ig.assign(race="Global"),
            nichd,
        ],
        ignore_index=True,
        sort=False,
    )
    combo["measure_clean"] = combo["measure"].str.upper().replace({"ABDOMINAL CIRC": "AC", "ABDOMINAL CIRC.": "AC", "HEAD CIRC": "HC", "HEAD CIRC.": "HC", "FEMUR LENGTH": "FL", "BIPARIETAL DIAMETER": "BPD"})
    out = combo[(combo["measure_clean"].isin(["AC", "HC", "FL", "BPD"])) & (combo["percentile"] == 50) & (combo["ga_week"].isin([20, 24, 28, 32, 36, 40]))]
    return out[["standard", "race", "measure_clean", "ga_week", "value"]].sort_values(["measure_clean", "ga_week", "standard"])


def source_data_inventory(frames: dict[str, pd.DataFrame], refs: dict[str, pd.DataFrame], pdfs: pd.DataFrame, wonder: pd.DataFrame) -> pd.DataFrame:
    rows = []
    source_counts = frames["source_record_counts"]
    for source, group in source_counts.groupby("source", observed=True):
        rows.append(
            {
                "source_group": source,
                "files_or_years": group["year"].nunique(),
                "records_or_rows": int(group["records"].sum()),
                "analysis_records_or_rows": int(group["analysis_records"].sum()),
                "role_in_analysis": "record-level aggregate analysis",
            }
        )
    for name, df in refs.items():
        rows.append(
            {
                "source_group": name,
                "files_or_years": 1,
                "records_or_rows": len(df),
                "analysis_records_or_rows": len(df),
                "role_in_analysis": "external fetal-growth standards comparison",
        }
    )
    for _, row in wonder.iterrows():
        rows.append(
            {
                "source_group": row["source_group"],
                "files_or_years": 1,
                "records_or_rows": int(row["raw_rows"]),
                "analysis_records_or_rows": int(row["raw_rows"]),
                "role_in_analysis": row["role_in_analysis"],
            }
        )
    rows.append(
        {
            "source_group": "Michaelson/Grantz/research PDFs",
            "files_or_years": len(pdfs),
            "records_or_rows": int(pdfs["pages"].fillna(0).sum()),
            "analysis_records_or_rows": int(pdfs["pages"].fillna(0).sum()),
            "role_in_analysis": "conceptual framework and literature basis",
        }
    )
    return pd.DataFrame(rows)


def denominator_concordance(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    nat = frames["natality_core"].groupby("year", observed=True)["births"].sum().reset_index()
    den = frames["linked_denominator_core"].groupby("year", observed=True)["linked_denominator_births"].sum().reset_index()
    out = nat.merge(den, on="year", how="inner")
    out["difference_linked_denominator_minus_natality"] = out["linked_denominator_births"] - out["births"]
    out["relative_difference_percent"] = out["difference_linked_denominator_minus_natality"] / out["births"] * 100
    return out


def count_flow_table(frames: dict[str, pd.DataFrame], model_ready_cells: pd.DataFrame, models: pd.DataFrame) -> pd.DataFrame:
    source_counts = frames["source_record_counts"]
    raw_natality = source_counts.loc[source_counts["source"] == "NCHS natality", "records"].sum()
    raw_linked_den = source_counts.loc[source_counts["source"] == "NCHS linked denominator", "records"].sum()
    raw_linked_num = source_counts.loc[source_counts["source"] == "NCHS linked infant death numerator", "records"].sum()
    raw_fetal = source_counts.loc[source_counts["source"] == "NCHS fetal death", "records"].sum()
    linked_den_rows = source_counts.loc[source_counts["source"] == "NCHS linked denominator", "analysis_records"].sum()
    linked_num_rows = source_counts.loc[source_counts["source"] == "NCHS linked infant death numerator", "analysis_records"].sum()
    cohort_den_rows = source_counts.loc[source_counts["source"] == "NCHS cohort linked denominator", "analysis_records"].sum()
    cohort_num_rows = source_counts.loc[source_counts["source"] == "NCHS cohort infant death numerator", "analysis_records"].sum()
    fetal_rows = source_counts.loc[source_counts["source"] == "NCHS fetal death", "analysis_records"].sum()
    model_ready_infant = model_ready_cells[model_ready_cells["infant_denominator_births"].fillna(0) > 0]
    model_ready_fetal = model_ready_cells[model_ready_cells["denominator_births_plus_fetal_deaths"].fillna(0) > 0]

    infant_model = models[models["outcome"] == "Cohort infant death"].head(1)
    fetal_model = models[models["outcome"] == "Fetal death"].head(1)
    rows = [
        {
            "stage": "Raw source records",
            "years": "source-specific",
            "unit": "records",
            "rows_or_cells": raw_natality + raw_linked_den + raw_linked_num + raw_fetal,
            "natality_records_or_births": raw_natality,
            "linked_denominator_records_or_births": raw_linked_den,
            "linked_infant_death_records_or_weighted": raw_linked_num,
            "fetal_death_records_or_deaths": raw_fetal,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Singleton valid natality rows",
            "years": "2016-2024",
            "unit": "rows",
            "rows_or_cells": frames["natality_core"]["births"].sum(),
            "natality_records_or_births": frames["natality_core"]["births"].sum(),
            "linked_denominator_records_or_births": np.nan,
            "linked_infant_death_records_or_weighted": np.nan,
            "fetal_death_records_or_deaths": np.nan,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Singleton valid linked denominator rows",
            "years": "2017-2024 period files",
            "unit": "rows",
            "rows_or_cells": linked_den_rows,
            "natality_records_or_births": np.nan,
            "linked_denominator_records_or_births": frames["linked_denominator_core"]["linked_denominator_births"].sum(),
            "linked_infant_death_records_or_weighted": np.nan,
            "fetal_death_records_or_deaths": np.nan,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Singleton valid linked infant-death rows",
            "years": "2017-2024 period files",
            "unit": "rows / weighted deaths",
            "rows_or_cells": linked_num_rows,
            "natality_records_or_births": np.nan,
            "linked_denominator_records_or_births": np.nan,
            "linked_infant_death_records_or_weighted": frames["linked_infant_deaths_core"]["infant_deaths_weighted"].sum(),
            "fetal_death_records_or_deaths": np.nan,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Singleton valid cohort denominator rows",
            "years": "2016-2023 birth cohorts",
            "unit": "rows",
            "rows_or_cells": cohort_den_rows,
            "natality_records_or_births": np.nan,
            "linked_denominator_records_or_births": frames["cohort_denominator_core"]["cohort_denominator_births"].sum(),
            "linked_infant_death_records_or_weighted": np.nan,
            "fetal_death_records_or_deaths": np.nan,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Singleton valid cohort infant-death rows",
            "years": "2016-2023 birth cohorts",
            "unit": "rows / unweighted deaths",
            "rows_or_cells": cohort_num_rows,
            "natality_records_or_births": np.nan,
            "linked_denominator_records_or_births": np.nan,
            "linked_infant_death_records_or_weighted": frames["cohort_infant_deaths_core"]["cohort_infant_deaths"].sum(),
            "fetal_death_records_or_deaths": np.nan,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Singleton valid fetal-death rows",
            "years": "2014-2024",
            "unit": "rows",
            "rows_or_cells": fetal_rows,
            "natality_records_or_births": np.nan,
            "linked_denominator_records_or_births": np.nan,
            "linked_infant_death_records_or_weighted": np.nan,
            "fetal_death_records_or_deaths": frames["fetal_core"]["fetal_deaths"].sum(),
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Harmonized infant model-ready cells",
            "years": "2016-2023 birth cohorts",
            "unit": "aggregate cells",
            "rows_or_cells": len(model_ready_infant),
            "natality_records_or_births": np.nan,
            "linked_denominator_records_or_births": model_ready_infant["infant_denominator_births"].fillna(0).sum(),
            "linked_infant_death_records_or_weighted": model_ready_infant["infant_deaths"].fillna(0).sum(),
            "fetal_death_records_or_deaths": np.nan,
            "fetal_denominator_observations": np.nan,
        },
        {
            "stage": "Harmonized fetal model-ready cells",
            "years": "2016-2024",
            "unit": "aggregate cells",
            "rows_or_cells": len(model_ready_fetal),
            "natality_records_or_births": model_ready_fetal["natality_births"].fillna(0).sum(),
            "linked_denominator_records_or_births": np.nan,
            "linked_infant_death_records_or_weighted": np.nan,
            "fetal_death_records_or_deaths": model_ready_fetal["fetal_deaths"].fillna(0).sum(),
            "fetal_denominator_observations": model_ready_fetal["denominator_births_plus_fetal_deaths"].fillna(0).sum(),
        },
    ]
    if not infant_model.empty:
        r = infant_model.iloc[0]
        rows.append(
            {
                "stage": "Infant model-comparison cells",
                "years": "2016-2023 cohorts, 24-42 weeks",
                "unit": "aggregate cells",
                "rows_or_cells": r["n_cells"],
                "natality_records_or_births": np.nan,
                "linked_denominator_records_or_births": r["denominator"],
                "linked_infant_death_records_or_weighted": r["events"],
                "fetal_death_records_or_deaths": np.nan,
                "fetal_denominator_observations": np.nan,
            }
        )
    if not fetal_model.empty:
        r = fetal_model.iloc[0]
        rows.append(
            {
                "stage": "Fetal model-comparison cells",
                "years": "2016-2024, 24-42 weeks",
                "unit": "aggregate cells",
                "rows_or_cells": r["n_cells"],
                "natality_records_or_births": np.nan,
                "linked_denominator_records_or_births": np.nan,
                "linked_infant_death_records_or_weighted": np.nan,
                "fetal_death_records_or_deaths": r["events"],
                "fetal_denominator_observations": r["denominator"],
            }
        )
    return pd.DataFrame(rows)


def reporting_checklist_table() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "reporting_domain": "Data source",
                "manuscript_location": "Data; Supplementary Tables 1-4",
                "audit_response": "Public NCHS natality, period/cohort linked birth-infant death, fetal-death files, CDC WONDER exports, and public fetal-growth standards are listed with local paths and roles.",
            },
            {
                "reporting_domain": "Linkage and aggregation",
                "manuscript_location": "Methods; Count-flow table",
                "audit_response": "Records are not treated as private individual data; they are collapsed into year/sex/gestational-age/100-g aggregate cells before outcome modeling.",
            },
            {
                "reporting_domain": "Eligibility",
                "manuscript_location": "Methods; Supplementary field map",
                "audit_response": "Primary analyses restrict to singleton records with usable sex, obstetric-estimate gestational age, and birthweight or delivery weight.",
            },
            {
                "reporting_domain": "Cohort-linked design",
                "manuscript_location": "Methods; Limitations",
                "audit_response": "Primary infant mortality uses user-created birth-cohort linked cells. Period-linked weighted RECWT analyses are retained only as sensitivity checks.",
            },
            {
                "reporting_domain": "Fetal-death denominator",
                "manuscript_location": "Methods; Limitations",
                "audit_response": "Fetal surfaces use fetal deaths divided by fetal deaths plus matched live births and are described as delivery-based mortality surfaces, not prospective hazards.",
            },
            {
                "reporting_domain": "Sparse cells and privacy",
                "manuscript_location": "Methods; Limitations",
                "audit_response": "Model comparisons restrict to cells with denominator >=50 and exclude internally inconsistent weighted cells; CDC WONDER suppression/privacy limits are not treated as individual evidence.",
            },
            {
                "reporting_domain": "Code and provenance",
                "manuscript_location": "Ethics/Data Availability; Supplement; Audit trail",
                "audit_response": "Scripts, processed CSVs, source inventory, SHA-256 hashes, ZIP integrity checks, and regeneration commands are packaged with the deliverable.",
            },
        ]
    )


def write_csv_and_latex(df: pd.DataFrame, name: str, caption: str, label: str, float_format: str = "%.3f") -> None:
    csv_path = TABLES / f"{name}.csv"
    tex_path = LATEX_TABLES / f"{name}.tex"
    df.to_csv(csv_path, index=False)
    display = compact_table_display(df, name)
    if name in {"expanded_table_model_comparison", "expanded_table_temporal_validation"}:
        latex = dataframe_to_compact_table(display, caption, label)
    else:
        latex = dataframe_to_wrapped_longtable(display, caption, label)
    tex_path.write_text(latex, encoding="utf-8")
    clean_name = name.replace("expanded_", "")
    (MANUSCRIPT_TABLES / f"{clean_name}.tex").write_text(latex, encoding="utf-8")


def write_covariate_subset_tables(cov_rates: pd.DataFrame) -> None:
    subsets = [
        ("expanded_table_covariate_bmi", ["bmi_group"], "Descriptive BMI-group mortality rates and rate ratios.", "tab:covariate_bmi"),
        (
            "expanded_table_covariate_conditions",
            ["diabetes", "hypertension", "smoking"],
            "Descriptive diabetes, hypertension, and smoking mortality rates and rate ratios.",
            "tab:covariate_conditions",
        ),
        (
            "expanded_table_covariate_race_ethnicity",
            ["race_hisp"],
            "Descriptive race/ethnicity-stratified mortality rates and rate ratios. Race/ethnicity is treated as social and clinical stratification, not genetic explanation.",
            "tab:covariate_race_ethnicity",
        ),
    ]
    for name, covariates, caption, label in subsets:
        subset = cov_rates[cov_rates["covariate"].isin(covariates)].copy()
        write_csv_and_latex(subset, name, caption, label)


def model_comparison_caption(models: pd.DataFrame) -> str:
    pieces = []
    for outcome, label in [("Cohort infant death", "Cohort infant models"), ("Fetal death", "Fetal models")]:
        row = models[models["outcome"] == outcome].head(1)
        if not row.empty:
            r = row.iloc[0]
            pieces.append(
                f"{label} used {r['n_cells']:,.0f} cells, {r['events']:,.1f} deaths, and {r['denominator']:,.0f} denominator observations"
            )
    sample_note = "; ".join(pieces)
    return (
        "In-sample aggregate-cell mortality model comparison. "
        "GA-only includes gestational age and gestational age squared; all non-GA-only rows also include sex. "
        "Cohort infant models use unweighted birth-cohort linked deaths; period-linked weighted models are reported only as sensitivity checks. "
        "Weighted AUC reconstructs positive event weights and negative non-event weights from each aggregate cell; full formulas are described in Methods. "
        f"{sample_note}."
    )


COLUMN_LABELS = {
    "source_group": "Source",
    "files_or_years": "Files/years",
    "records_or_rows": "Raw rows",
    "analysis_records_or_rows": "Analysis rows",
    "role_in_analysis": "Role",
    "stage": "Stage",
    "years": "Years",
    "unit": "Unit",
    "rows_or_cells": "Rows/cells",
    "live_births": "Live births",
    "infant_deaths": "Infant deaths",
    "notes": "Notes",
    "natality_records_or_births": "Natality",
    "linked_denominator_records_or_births": "Linked denom",
    "linked_infant_death_records_or_weighted": "Infant num",
    "cohort_denominator_births": "Cohort births",
    "cohort_infant_deaths": "Cohort infant deaths",
    "infant_deaths": "Infant deaths",
    "period_infant_denominator_births": "Period denom births",
    "period_infant_deaths_weighted": "Period weighted deaths",
    "period_infant_mortality_per_1000": "Period deaths/1000",
    "fetal_death_records_or_deaths": "Fetal deaths",
    "fetal_denominator_observations": "Fetal denom",
    "natality_births": "Natality births",
    "infant_denominator_births": "Infant denom births",
    "validation_design": "Validation design",
    "train_years": "Train years",
    "validation_years": "Validation years",
    "train_cells": "Train cells",
    "validation_cells": "Validation cells",
    "train_events": "Train events",
    "validation_events": "Validation events",
    "validation_denominator": "Validation denominator",
    "validation_brier": "Validation Brier",
    "validation_weighted_auc": "Validation AUC",
    "validation_neg2_log_likelihood": "Validation -2LL",
    "validation_year": "Validation year",
    "threshold_per_1000": "Threshold/1000",
    "flagged_denominator": "Flagged denominator",
    "observed_events_flagged": "Flagged events",
    "net_benefit": "Net benefit",
    "net_benefit_minus_treat_all": "NB - treat all",
    "net_benefit_minus_treat_none": "NB - treat none",
    "endpoint": "Endpoint",
    "year_fixed_effects": "Year FE",
    "calibration_decile": "Decile",
    "observed_events": "Observed events",
    "expected_events": "Expected events",
    "observed_rate_per_1000": "Observed/1000",
    "predicted_rate_per_1000": "Predicted/1000",
    "observed_expected_ratio": "O/E",
    "reporting_domain": "Reporting domain",
    "manuscript_location": "Location",
    "audit_response": "Audit response",
    "local_file": "Local file",
    "raw_rows": "Rows",
    "primary_count_column": "Count field",
    "primary_count_sum": "Count sum",
    "source": "Source",
    "year": "Year",
    "zip_file": "ZIP file",
    "member": "Member",
    "records": "Records",
    "singleton_records": "Singleton records",
    "analysis_records": "Analysis records",
    "births": "Births",
    "linked_denominator_births": "Linked births",
    "difference_linked_denominator_minus_natality": "Difference",
    "relative_difference_percent": "Rel diff (%)",
    "model_family": "Model",
    "sex": "Sex",
    "n_ga_points": "GA pts",
    "births_in_fit": "Births in fit",
    "rmse_g": "RMSE (g)",
    "mape_percent": "MAPE (%)",
    "log_r2": "log R2",
    "bca_a": "BCA a",
    "bca_eta": "BCA eta",
    "bca_b": "BCA b",
    "bca_c_weeks": "BCA c (wk)",
    "bca_t0_weeks": "BCA t0 (wk)",
    "bca_w_ref_g": "BCA Wref (g)",
    "coefficients": "Coefficients",
    "outcome": "Outcome",
    "growth_zone": "Growth zone",
    "scenario": "Scenario",
    "deaths": "Deaths",
    "denominator": "Denominator",
    "rate_per_1000": "Rate/1000",
    "rate_ratio_vs_p10_p90": "RR vs p10-p90",
    "rr_95ci_lower": "RR 95% CI lower",
    "rr_95ci_upper": "RR 95% CI upper",
    "rr_95ci": "RR (95% CI)",
    "residual_bin": "Residual bin",
    "model": "Model",
    "cells": "Cells",
    "n_cells": "Cells",
    "events": "Events",
    "aic": "AIC",
    "brier": "Brier",
    "weighted_auc": "Weighted AUC",
    "pseudo_r2_deviance": "Pseudo R2",
    "covariate": "Covariate",
    "level": "Level",
    "covariate_total_denominator": "Covariate denominator",
    "share_of_covariate_denominator": "Share",
    "reference_rate_per_1000": "Reference rate/1000",
    "rate_ratio_vs_reference": "RR vs reference",
    "ga_week": "GA week",
    "us_birthweight_p10": "US BW p10",
    "us_birthweight_p50": "US BW p50",
    "us_birthweight_p90": "US BW p90",
    "who_efw_p10": "WHO EFW p10",
    "who_efw_p50": "WHO EFW p50",
    "who_efw_p90": "WHO EFW p90",
    "ig_efw_p10": "IG EFW p10",
    "ig_efw_p50": "IG EFW p50",
    "ig_efw_p90": "IG EFW p90",
    "who_efw_p50_minus_us_birthweight_p50": "WHO-US p50",
    "ig_efw_p50_minus_us_birthweight_p50": "IG-US p50",
    "standard": "Standard",
    "race": "Group",
    "measure_clean": "Measure",
    "value": "Value",
    "metric": "Metric",
    "pearson": "Pearson",
    "spearman": "Spearman",
    "weighted_pearson": "Weighted Pearson",
    "bca_relative_residual": "BCA relative residual",
    "bca_abs_relative_residual": "BCA abs relative residual",
    "age_at_death_group": "Age at death",
    "infant_deaths_weighted": "Weighted infant deaths",
    "ucodr130": "Infant cause recode",
    "iicod": "Fetal cause code",
    "fetal_deaths": "Fetal deaths",
    "document": "Document",
    "pages": "Pages",
    "keyword_binary_cellular": "Binary cellular",
    "keyword_fetal": "Fetal",
    "keyword_growth": "Growth",
    "keyword_aging": "Aging",
    "keyword_covid": "COVID",
    "keyword_universal": "Universal",
    "keyword_mitotic": "Mitotic",
    "keyword_grantz": "Grantz",
}


INTEGER_COLUMNS = {
    "year",
    "records_or_rows",
    "analysis_records_or_rows",
    "raw_rows",
    "primary_count_sum",
    "records",
    "singleton_records",
    "analysis_records",
    "births",
    "linked_denominator_births",
    "difference_linked_denominator_minus_natality",
    "n_ga_points",
    "births_in_fit",
    "denominator",
    "rows_or_cells",
    "live_births",
    "natality_records_or_births",
    "linked_denominator_records_or_births",
    "fetal_death_records_or_deaths",
    "fetal_denominator_observations",
    "natality_births",
    "infant_denominator_births",
    "validation_denominator",
    "validation_year",
    "train_cells",
    "validation_cells",
    "n_cells",
    "cells",
    "flagged_denominator",
    "ga_week",
    "covariate_total_denominator",
    "files_or_years",
    "pages",
}


ONE_DECIMAL_COLUMNS = {
    "deaths",
    "events",
    "aic",
    "rmse_g",
    "infant_deaths_weighted",
    "infant_deaths",
    "linked_infant_death_records_or_weighted",
    "cohort_infant_deaths",
    "infant_deaths",
    "period_infant_deaths_weighted",
    "observed_events_flagged",
    "fetal_deaths",
    "train_events",
    "validation_events",
    "validation_neg2_log_likelihood",
    "observed_events",
    "expected_events",
}
THREE_DECIMAL_COLUMNS = {
    "mape_percent",
    "log_r2",
    "rate_per_1000",
    "rate_ratio_vs_p10_p90",
    "rr_95ci_lower",
    "rr_95ci_upper",
    "weighted_auc",
    "pseudo_r2_deviance",
    "rate_ratio_vs_reference",
    "reference_rate_per_1000",
    "pearson",
    "spearman",
    "weighted_pearson",
    "bca_a",
    "bca_eta",
    "bca_b",
    "bca_c_weeks",
    "bca_t0_weeks",
    "relative_difference_percent",
    "share_of_covariate_denominator",
    "validation_weighted_auc",
    "observed_rate_per_1000",
    "predicted_rate_per_1000",
    "observed_expected_ratio",
    "threshold_per_1000",
    "net_benefit",
    "net_benefit_minus_treat_all",
    "net_benefit_minus_treat_none",
}
WEIGHT_COLUMNS = {
    "us_birthweight_p10",
    "us_birthweight_p50",
    "us_birthweight_p90",
    "who_efw_p10",
    "who_efw_p50",
    "who_efw_p90",
    "ig_efw_p10",
    "ig_efw_p50",
    "ig_efw_p90",
    "who_efw_p50_minus_us_birthweight_p50",
    "ig_efw_p50_minus_us_birthweight_p50",
    "value",
    "bca_w_ref_g",
}


def compact_table_display(df: pd.DataFrame, name: str) -> pd.DataFrame:
    display = df.copy()
    if name == "expanded_table_growth_zone_rate_ratios" and {"rate_ratio_vs_p10_p90", "rr_95ci_lower", "rr_95ci_upper"}.issubset(display.columns):
        display["rr_95ci"] = display.apply(
            lambda row: (
                ""
                if pd.isna(row["rate_ratio_vs_p10_p90"]) or pd.isna(row["rr_95ci_lower"]) or pd.isna(row["rr_95ci_upper"])
                else f"{row['rate_ratio_vs_p10_p90']:.3f} ({row['rr_95ci_lower']:.3f}-{row['rr_95ci_upper']:.3f})"
            ),
            axis=1,
        )
        display = display.drop(columns=["rate_ratio_vs_p10_p90", "rr_95ci_lower", "rr_95ci_upper"])
    if name == "expanded_table_growth_model_fit":
        # Parameters and coefficients are retained in the CSV supplement;
        # omitting them keeps the main fit table readable on a journal page.
        keep_cols = [
            c
            for c in ["model_family", "sex", "n_ga_points", "births_in_fit", "rmse_g", "mape_percent", "log_r2"]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_bca_proxy_parameters":
        keep_cols = [
            c
            for c in ["sex", "bca_a", "bca_eta", "bca_b", "bca_c_weeks", "bca_t0_weeks", "bca_w_ref_g", "mape_percent"]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_record_counts_by_file" and "member" in display.columns:
        display = display.drop(columns=["member"])
    if name == "expanded_table_wonder_export_inventory" and "local_file" in display.columns:
        # Full paths stay in the CSV data supplement; the typeset table keeps
        # source names and counts so it fits reliably in PDF.
        display = display.drop(columns=["local_file"])
    if name == "expanded_table_source_pdf_inventory":
        keep_cols = [c for c in ["document", "pages"] if c in display.columns]
        display = display[keep_cols].copy()
    if name == "expanded_table_model_comparison":
        keep_cols = [c for c in ["outcome", "model", "aic", "brier", "weighted_auc", "pseudo_r2_deviance"] if c in display.columns]
        display = display[keep_cols].copy()
    if name == "expanded_table_count_flow":
        keep_cols = [
            c
            for c in [
                "stage",
                "years",
                "unit",
                "rows_or_cells",
                "natality_records_or_births",
                "linked_denominator_records_or_births",
                "linked_infant_death_records_or_weighted",
                "fetal_death_records_or_deaths",
                "fetal_denominator_observations",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_year_fixed_effect_sensitivity":
        keep_cols = [c for c in ["outcome", "model", "aic", "brier", "weighted_auc", "pseudo_r2_deviance"] if c in display.columns]
        display = display[keep_cols].copy()
    if name == "expanded_table_temporal_validation":
        keep_cols = [
            c
            for c in [
                "outcome",
                "model",
                "train_years",
                "validation_years",
                "validation_brier",
                "validation_weighted_auc",
                "validation_neg2_log_likelihood",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_temporal_calibration_deciles":
        keep_cols = [
            c
            for c in [
                "outcome",
                "model",
                "calibration_decile",
                "observed_events",
                "expected_events",
                "denominator",
                "observed_rate_per_1000",
                "predicted_rate_per_1000",
                "observed_expected_ratio",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name.startswith("expanded_table_covariate_"):
        keep_cols = [
            c
            for c in [
                "outcome",
                "covariate",
                "level",
                "deaths",
                "denominator",
                "rate_per_1000",
                "rate_ratio_vs_reference",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_correlation_summary":
        keep_cols = [c for c in ["outcome", "metric", "n_cells", "pearson", "spearman", "weighted_pearson"] if c in display.columns]
        display = display[keep_cols].copy()
    if name == "expanded_table_temporal_train_curve_sensitivity":
        keep_cols = [
            c
            for c in [
                "validation_design",
                "outcome",
                "model",
                "validation_brier",
                "validation_weighted_auc",
                "validation_neg2_log_likelihood",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_leave_one_year_out_validation":
        keep_cols = [
            c
            for c in [
                "outcome",
                "model",
                "validation_year",
                "validation_brier",
                "validation_weighted_auc",
                "validation_neg2_log_likelihood",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_temporal_decision_curve":
        keep_cols = [
            c
            for c in [
                "outcome",
                "model",
                "threshold_per_1000",
                "flagged_denominator",
                "observed_events_flagged",
                "net_benefit",
                "net_benefit_minus_treat_all",
            ]
            if c in display.columns
        ]
        display = display[keep_cols].copy()
    if name == "expanded_table_infant_endpoint_comparison":
        keep_cols = [
            c
            for c in ["endpoint", "years", "growth_zone", "cells", "deaths", "denominator", "rate_per_1000", "rate_ratio_vs_p10_p90"]
            if c in display.columns
        ]
        display = display[keep_cols].copy()

    for col in display.columns:
        if col == "residual_bin":
            display[col] = display[col].astype(str).str.replace("<-50%", "< -50%", regex=False).str.replace(">+50%", "> +50%", regex=False)
        elif col in {"brier", "validation_brier"}:
            display[col] = pd.to_numeric(display[col], errors="coerce").map(lambda x: "" if pd.isna(x) else f"{x:.2e}")
        elif col in INTEGER_COLUMNS:
            display[col] = pd.to_numeric(display[col], errors="coerce").map(lambda x: "" if pd.isna(x) else f"{x:.0f}")
        elif col in ONE_DECIMAL_COLUMNS:
            display[col] = pd.to_numeric(display[col], errors="coerce").map(lambda x: "" if pd.isna(x) else f"{x:.1f}")
        elif col in THREE_DECIMAL_COLUMNS:
            display[col] = pd.to_numeric(display[col], errors="coerce").map(lambda x: "" if pd.isna(x) else f"{x:.3f}")
        elif col in WEIGHT_COLUMNS:
            display[col] = pd.to_numeric(display[col], errors="coerce").map(lambda x: "" if pd.isna(x) else f"{x:.1f}")
        else:
            display[col] = display[col].fillna("").astype(str)
    display = display.rename(columns={col: COLUMN_LABELS.get(col, col.replace("_", " ")) for col in display.columns})
    return display


def latex_cell(value: object) -> str:
    s = str(value)
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    for old, new in replacements:
        s = s.replace(old, new)
    s = s.replace("<", r"$<$").replace(">", r"$>$")
    return s


def dataframe_to_wrapped_longtable(display: pd.DataFrame, caption: str, label: str) -> str:
    n_cols = max(1, len(display.columns))
    width = 0.86 / n_cols
    if n_cols >= 5:
        width = min(width, 0.20)
    colspec = "@{}" + "".join([rf">{{\raggedright\arraybackslash}}p{{{width:.3f}\linewidth}}" for _ in range(n_cols)]) + "@{}"
    header = " & ".join(latex_cell(c) for c in display.columns) + r" \\"
    rows = [" & ".join(latex_cell(v) for v in row) + r" \\" for row in display.itertuples(index=False, name=None)]
    body = "\n".join(rows)
    return rf"""\begingroup
\scriptsize
\setlength{{\tabcolsep}}{{2pt}}
\renewcommand{{\arraystretch}}{{1.12}}
\begin{{longtable}}{{{colspec}}}
\caption{{{latex_cell(caption)}}} \label{{{label}}} \\
\toprule
{header}
\midrule
\endfirsthead
\caption[]{{{latex_cell(caption)}}} \\
\toprule
{header}
\midrule
\endhead
\midrule
\multicolumn{{{n_cols}}}{{r}}{{Continued on next page}} \\
\midrule
\endfoot
\bottomrule
\endlastfoot
{body}
\end{{longtable}}
\endgroup
"""


def dataframe_to_compact_table(display: pd.DataFrame, caption: str, label: str) -> str:
    n_cols = len(display.columns)
    if n_cols == 6:
        colspec = "@{}llrrrr@{}"
    elif n_cols == 7:
        colspec = "@{}llccrrr@{}"
    else:
        colspec = "@{}" + "l" * n_cols + "@{}"
    header = " & ".join(latex_cell(c) for c in display.columns) + r" \\"
    rows = [" & ".join(latex_cell(v) for v in row) + r" \\" for row in display.itertuples(index=False, name=None)]
    body = "\n".join(rows)
    return rf"""\begin{{table}}[htbp]
\centering
\scriptsize
\setlength{{\tabcolsep}}{{3pt}}
\renewcommand{{\arraystretch}}{{1.08}}
\caption{{{latex_cell(caption)}}}
\label{{{label}}}
\begin{{tabular}}{{{colspec}}}
\toprule
{header}
\midrule
{body}
\bottomrule
\end{{tabular}}
\end{{table}}
"""


def plot_all(
    growth_curve: pd.DataFrame,
    natality_metrics: pd.DataFrame,
    infant_surface: pd.DataFrame,
    fetal_surface: pd.DataFrame,
    zone_risk: pd.DataFrame,
    cov_rates: pd.DataFrame,
    refs: dict[str, pd.DataFrame],
    standard_comp: pd.DataFrame,
    pdfs: pd.DataFrame,
) -> None:
    density = natality_metrics.groupby(["ga_week", "weight_band_g"], observed=True)["natality_births"].sum().reset_index()
    pivot = density.pivot(index="weight_band_g", columns="ga_week", values="natality_births").fillna(0)
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(np.log10(pivot + 1), cmap="viridis", ax=ax, cbar_kws={"label": "log10(live births + 1)"})
    ax.set_title("Record-level NCHS natality singleton live-birth density, 2016-2024")
    ax.set_xlabel("Obstetric-estimate gestational age (weeks)")
    ax.set_ylabel("Birthweight band (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig1_record_live_birth_density.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 6))
    for sex, g in growth_curve[growth_curve["ga_week"].between(22, 42)].groupby("sex", observed=True):
        ax.plot(g["ga_week"], g["p50_g"], label=f"U.S. birthweight p50 {sex}", linewidth=2)
        ax.plot(g["ga_week"], g["expected_weight_g"], linestyle="--", linewidth=1.5, label=f"log-cubic expected {sex}")
        ax.plot(g["ga_week"], g["bca_expected_weight_g"], linestyle=":", linewidth=1.8, label=f"BCA proxy expected {sex}")
    who = refs["who"][(refs["who"]["measure"] == "EFW") & (refs["who"]["percentile"] == 50)]
    ig = refs["intergrowth_efw"][refs["intergrowth_efw"]["percentile"] == 50]
    ax.plot(who["ga_week"], who["value"], color="black", linewidth=1.5, label="WHO EFW p50")
    ax.plot(ig["ga_week"], ig["value"], color="tab:purple", linewidth=1.5, label="INTERGROWTH EFW p50")
    ax.set_title("Record-level U.S. birthweight curves with WHO and INTERGROWTH EFW references")
    ax.set_xlabel("Gestational age (weeks)")
    ax.set_ylabel("Weight (g)")
    ax.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig2_us_growth_vs_external_efw.png")
    plt.close(fig)

    infant_plot = infant_surface[(infant_surface["ga_week"].between(24, 42)) & (infant_surface["infant_denominator_births"] >= 50)]
    piv = infant_plot.pivot_table(index="weight_band_g", columns="ga_week", values="infant_mortality_per_1000", aggfunc="mean")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(np.log10(piv + 0.01), cmap="magma", ax=ax, cbar_kws={"label": "log10(deaths per 1,000 + 0.01)"})
    ax.set_title("Record-level birth-cohort linked infant mortality surface, 2016-2023 cohorts")
    ax.set_xlabel("Gestational age (weeks)")
    ax.set_ylabel("Birthweight band (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig3_infant_mortality_surface_record_level.png")
    plt.close(fig)

    fetal_plot = fetal_surface[(fetal_surface["ga_week"].between(20, 42)) & (fetal_surface["denominator_births_plus_fetal_deaths"] >= 20)]
    piv = fetal_plot.pivot_table(index="weight_band_g", columns="ga_week", values="fetal_mortality_per_1000", aggfunc="mean")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(np.log10(piv + 0.01), cmap="rocket_r", ax=ax, cbar_kws={"label": "log10(fetal deaths per 1,000 + 0.01)"})
    ax.set_title("Record-level fetal mortality surface with aggregate denominator, 2016-2024")
    ax.set_xlabel("Gestational age (weeks)")
    ax.set_ylabel("Delivery-weight/birthweight band (g)")
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig4_fetal_mortality_surface_record_level.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 5))
    order = ["Below empirical p10", "Empirical p10-p90", "Above empirical p90"]
    plot = zone_risk.copy()
    plot["growth_zone"] = pd.Categorical(plot["growth_zone"], order, ordered=True)
    sns.barplot(data=plot, x="growth_zone", y="rate_ratio_vs_p10_p90", hue="outcome", ax=ax)
    ax.axhline(1, color="black", linewidth=1)
    ax.set_title("Mortality rate ratios by empirical growth zone")
    ax.set_xlabel("")
    ax.set_ylabel("Rate ratio vs empirical p10-p90")
    ax.tick_params(axis="x", rotation=20)
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig5_growth_zone_rate_ratios.png")
    plt.close(fig)

    focus = cov_rates[
        (cov_rates["covariate"].isin(["smoking", "diabetes", "hypertension", "bmi_group"]))
        & (cov_rates["share_of_covariate_denominator"] >= 0.005)
        & (cov_rates["level"] != "Unknown")
    ].copy()
    fig, ax = plt.subplots(figsize=(11, 6))
    sns.barplot(data=focus, x="level", y="rate_ratio_vs_reference", hue="outcome", ax=ax)
    ax.axhline(1, color="black", linewidth=1)
    ax.set_title("Selected covariate-specific mortality rate ratios")
    ax.set_xlabel("")
    ax.set_ylabel("Rate ratio vs covariate reference")
    ax.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig6_covariate_rate_ratios.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5))
    comp = standard_comp.copy()
    ax.plot(comp["ga_week"], comp["who_efw_p50_minus_us_birthweight_p50"], marker="o", label="WHO EFW p50 - U.S. birthweight p50")
    ax.plot(comp["ga_week"], comp["ig_efw_p50_minus_us_birthweight_p50"], marker="o", label="INTERGROWTH EFW p50 - U.S. birthweight p50")
    ax.axhline(0, color="black", linewidth=1)
    ax.set_title("Median fetal-weight standards versus U.S. birthweight medians")
    ax.set_xlabel("Gestational age (weeks)")
    ax.set_ylabel("Difference (g)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "expanded_fig7_external_standard_differences.png")
    plt.close(fig)


def mirror_clean_figure_names() -> None:
    figure_map = {
        "expanded_fig1_record_live_birth_density.png": "fig1_record_live_birth_density.png",
        "expanded_fig2_us_growth_vs_external_efw.png": "fig2_us_growth_vs_external_efw.png",
        "expanded_fig3_infant_mortality_surface_record_level.png": "fig3_infant_mortality_surface_record_level.png",
        "expanded_fig4_fetal_mortality_surface_record_level.png": "fig4_fetal_mortality_surface_record_level.png",
        "expanded_fig5_growth_zone_rate_ratios.png": "fig5_growth_zone_rate_ratios.png",
        "expanded_fig6_covariate_rate_ratios.png": "fig6_covariate_rate_ratios.png",
        "expanded_fig7_external_standard_differences.png": "fig7_external_standard_differences.png",
    }
    for old_name, clean_name in figure_map.items():
        source = FIGURES / old_name
        if source.exists():
            shutil.copy2(source, MANUSCRIPT_FIGURES / clean_name)


def make_table_outputs(
    frames: dict[str, pd.DataFrame],
    model_ready_cells: pd.DataFrame,
    growth: pd.DataFrame,
    fit: pd.DataFrame,
    zone_risk: pd.DataFrame,
    infant_sensitivity: pd.DataFrame,
    residual_bins: pd.DataFrame,
    correlations: pd.DataFrame,
    models: pd.DataFrame,
    year_sensitivity: pd.DataFrame,
    temporal_models: pd.DataFrame,
    temporal_calibration: pd.DataFrame,
    temporal_curve_sensitivity: pd.DataFrame,
    leave_one_year_out: pd.DataFrame,
    temporal_decision_curve: pd.DataFrame,
    infant_endpoint_compare: pd.DataFrame,
    cov_rates: pd.DataFrame,
    refs: dict[str, pd.DataFrame],
    standard_comp: pd.DataFrame,
    pdfs: pd.DataFrame,
    wonder: pd.DataFrame,
) -> pd.DataFrame:
    inventory = source_data_inventory(frames, refs, pdfs, wonder)
    concordance = denominator_concordance(frames)
    count_flow = count_flow_table(frames, model_ready_cells, models)
    reporting_checklist = reporting_checklist_table()
    field_map = pd.DataFrame(
        [
            {"file_family": "Natality", "variable": "sex", "position": "475", "role": "sex-specific growth modeling"},
            {"file_family": "Natality", "variable": "DPLURAL", "position": "454", "role": "singleton restriction"},
            {"file_family": "Natality", "variable": "OEGest_Comb", "position": "499-500", "role": "gestational-age axis"},
            {"file_family": "Natality", "variable": "DBWT", "position": "504-507", "role": "live-birth birthweight"},
            {"file_family": "Linked denominator / linked numerator", "variable": "sex", "position": "475", "role": "sex-specific linked-birth modeling"},
            {"file_family": "Linked denominator / linked numerator", "variable": "DPLURAL", "position": "454", "role": "singleton restriction"},
            {"file_family": "Linked denominator / linked numerator", "variable": "OEGest_Comb", "position": "499-500", "role": "gestational-age axis"},
            {"file_family": "Linked denominator / linked numerator", "variable": "BRTHWGT", "position": "512-515", "role": "linked-file birthweight"},
            {"file_family": "Cohort linked denominator / numerator", "variable": "DOB_YY", "position": "9-12", "role": "birth-cohort numerator filtering"},
            {"file_family": "Cohort linked denominator / numerator", "variable": "RESTATUS", "position": "104", "role": "resident-record filtering for user-created cohort file"},
            {"file_family": "Cohort linked denominator / numerator", "variable": "CO_SEQNUM / CO_YOD", "position": "365-371 / 372-375", "role": "NCHS cohort linkage identifiers documented for user-created cohort files"},
            {"file_family": "Natality/linked birth covariates", "variable": "MRACEHISP", "position": "117", "role": "social/demographic stratification"},
            {"file_family": "Natality/linked birth covariates", "variable": "CIG_REC", "position": "269", "role": "smoking stratification"},
            {"file_family": "Natality/linked birth covariates", "variable": "BMI_R", "position": "287", "role": "BMI stratification"},
            {"file_family": "Linked infant death numerator", "variable": "AGEDX", "position": "1356-1358", "role": "age-at-death subgroup"},
            {"file_family": "Linked infant death numerator", "variable": "UCODR130", "position": "1373-1375", "role": "cause-of-death subgroup"},
            {"file_family": "Linked infant death numerator", "variable": "RECWT", "position": "1377-1384", "role": "period-linked numerator weighting; creates non-integer death counts"},
            {"file_family": "Fetal death", "variable": "sex", "position": "316", "role": "sex-specific fetal-death surface"},
            {"file_family": "Fetal death", "variable": "DPLURAL", "position": "301", "role": "singleton restriction"},
            {"file_family": "Fetal death", "variable": "OEGest_Comb", "position": "340-341", "role": "gestational-age axis"},
            {"file_family": "Fetal death", "variable": "DBWT", "position": "349-352", "role": "delivery-weight axis"},
            {"file_family": "Fetal death", "variable": "IICOD", "position": "2603-2607", "role": "initiating cause of fetal death"},
        ]
    )
    source_counts = frames["source_record_counts"].sort_values(["source", "year"])
    age_death = frames["cohort_infant_deaths_age"].groupby("age_at_death_group", observed=True)["cohort_infant_deaths"].sum().reset_index()
    infant_causes = frames["cohort_infant_deaths_causes"].groupby("ucodr130", observed=True)["cohort_infant_deaths"].sum().reset_index().sort_values("cohort_infant_deaths", ascending=False).head(15)
    fetal_causes = frames["fetal_causes"].groupby("iicod", observed=True)["fetal_deaths"].sum().reset_index().sort_values("fetal_deaths", ascending=False).head(15)
    selected_cov = cov_rates[
        (cov_rates["covariate"].isin(["smoking", "diabetes", "hypertension", "bmi_group", "race_hisp"]))
        & (cov_rates["share_of_covariate_denominator"] >= 0.005)
    ].sort_values(["outcome", "covariate", "rate_ratio_vs_reference"], ascending=[True, True, False])
    biometry = biometry_standard_table(refs)
    bca_params = fit[fit["model_family"] == "BCA proxy equation"][
        ["sex", "bca_a", "bca_eta", "bca_b", "bca_c_weeks", "bca_t0_weeks", "bca_w_ref_g", "rmse_g", "mape_percent", "log_r2"]
    ].copy()

    write_csv_and_latex(inventory, "expanded_table_data_inventory", "Expanded public data inventory used in the public-data validation framework.", "tab:inventory")
    write_csv_and_latex(wonder, "expanded_table_wonder_export_inventory", "CDC WONDER aggregate exports retained as stage-1 cross-checks.", "tab:wonder_inventory")
    write_csv_and_latex(field_map, "expanded_table_fixed_width_field_map", "Fixed-width fields used for the record-level extraction.", "tab:field_map")
    write_csv_and_latex(source_counts, "expanded_table_record_counts_by_file", "Record counts by parsed public-use file.", "tab:record_counts")
    write_csv_and_latex(count_flow, "expanded_table_count_flow", "Count-flow table separating records, rows, weighted deaths, model-ready cells, and model-comparison cells.", "tab:count_flow")
    write_csv_and_latex(concordance, "expanded_table_denominator_concordance", "Linked denominator and natality singleton-count concordance.", "tab:denominator_concordance")
    write_csv_and_latex(
        fit,
        "expanded_table_growth_model_fit",
        "Expected-size curve fit to record-level NCHS birthweight means. The BCA proxy equation uses N*=W/3500 g and a fitted gestational-age offset.",
        "tab:growth_fit",
    )
    write_csv_and_latex(
        bca_params,
        "expanded_table_bca_proxy_parameters",
        "Fitted BCA proxy-equation parameters. N* is birthweight divided by 3500 g; parameters are public-data curve-fit quantities, not direct cellular measurements.",
        "tab:bca_proxy_parameters",
    )
    write_csv_and_latex(zone_risk, "expanded_table_growth_zone_rate_ratios", "Mortality rates and rate ratios by empirical growth zone.", "tab:zone_rate_ratios")
    write_csv_and_latex(
        infant_sensitivity,
        "expanded_table_infant_period_weight_sensitivity",
        "Infant-death growth-zone sensitivity to excluding period-linked cells where weighted infant deaths exceed same-cell linked denominator births.",
        "tab:infant_period_weight_sensitivity",
    )
    write_csv_and_latex(residual_bins, "expanded_table_residual_bins", "Mortality rates by compact residual bin.", "tab:residual_bins")
    write_csv_and_latex(correlations, "expanded_table_correlation_summary", "Aggregate-bin correlations between residual metrics and mortality rates.", "tab:correlations")
    write_csv_and_latex(models, "expanded_table_model_comparison", model_comparison_caption(models), "tab:model_comparison", float_format="%.6f")
    write_csv_and_latex(
        year_sensitivity,
        "expanded_table_year_fixed_effect_sensitivity",
        "In-sample sensitivity adding calendar-year fixed effects. This checks whether benchmark patterns persist after absorbing year-to-year shifts.",
        "tab:year_fixed_effect_sensitivity",
        float_format="%.6f",
    )
    write_csv_and_latex(
        temporal_models,
        "expanded_table_temporal_validation",
        "Temporal out-of-sample benchmark. Cohort infant models validate on 2021-2023 cells and fetal models validate on 2022-2024 cells; validation -2LL is reported instead of AIC.",
        "tab:temporal_validation",
        float_format="%.6f",
    )
    write_csv_and_latex(
        temporal_calibration,
        "expanded_table_temporal_calibration_deciles",
        "Temporal validation calibration by denominator-weighted predicted-risk decile. Expected events are predicted risk times denominator within validation cells.",
        "tab:temporal_calibration_deciles",
        float_format="%.6f",
    )
    write_csv_and_latex(
        temporal_curve_sensitivity,
        "expanded_table_temporal_train_curve_sensitivity",
        "Temporal sensitivity refitting expected-size curves on training-period natality data before validating on held-out later years.",
        "tab:temporal_train_curve_sensitivity",
        float_format="%.6f",
    )
    write_csv_and_latex(
        leave_one_year_out,
        "expanded_table_leave_one_year_out_validation",
        "Leave-one-year-out validation across cohort infant and fetal mortality surfaces.",
        "tab:leave_one_year_out_validation",
        float_format="%.6f",
    )
    write_csv_and_latex(
        temporal_decision_curve,
        "expanded_table_temporal_decision_curve",
        "Temporal validation decision-curve style net-benefit summary at selected risk thresholds.",
        "tab:temporal_decision_curve",
        float_format="%.6f",
    )
    write_csv_and_latex(
        infant_endpoint_compare,
        "expanded_table_infant_endpoint_comparison",
        "Birth-cohort linked primary infant endpoint compared with period-linked weighted sensitivity endpoint.",
        "tab:infant_endpoint_comparison",
    )
    write_csv_and_latex(reporting_checklist, "expanded_table_reporting_checklist", "RECORD/STROBE-style reporting checklist for public routinely collected data.", "tab:reporting_checklist")
    write_csv_and_latex(selected_cov, "expanded_table_covariate_rate_ratios", "Selected covariate-specific mortality rates and rate ratios.", "tab:covariate_rates")
    write_covariate_subset_tables(selected_cov)
    write_csv_and_latex(standard_comp, "expanded_table_external_efw_comparison", "WHO and INTERGROWTH EFW medians compared with U.S. birthweight medians.", "tab:external_efw")
    write_csv_and_latex(biometry, "expanded_table_biometry_standards", "WHO, INTERGROWTH, and NICHD biometry standards at selected gestational ages.", "tab:biometry_standards")
    write_csv_and_latex(age_death, "expanded_table_age_at_infant_death", "Cohort linked infant deaths by age-at-death group.", "tab:age_death")
    write_csv_and_latex(infant_causes, "expanded_table_infant_cause_recodes", "Top cohort linked infant-death 130-cause recodes.", "tab:infant_causes")
    write_csv_and_latex(fetal_causes, "expanded_table_fetal_initiating_causes", "Top initiating fetal-death ICD-10 codes.", "tab:fetal_causes")
    write_csv_and_latex(pdfs, "expanded_table_source_pdf_inventory", "Uploaded conceptual and literature PDF inventory.", "tab:source_pdfs")
    return inventory


def latex_escape(text: str) -> str:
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
    )


def write_expanded_latex(summary: dict[str, float]) -> None:
    data_table_inputs = [
        "expanded_table_count_flow",
        "expanded_table_denominator_concordance",
    ]
    result_table_inputs = [
        "expanded_table_growth_model_fit",
        "expanded_table_growth_zone_rate_ratios",
        "expanded_table_model_comparison",
        "expanded_table_temporal_validation",
    ]
    data_tables_tex = "\n".join(f"\\input{{tables/{name.replace('expanded_', '')}.tex}}" for name in data_table_inputs)
    result_tables_tex = "\n".join(f"\\input{{tables/{name.replace('expanded_', '')}.tex}}" for name in result_table_inputs)
    report = rf"""\documentclass[11pt]{{article}}

\usepackage[margin=0.85in]{{geometry}}
\usepackage{{graphicx}}
\usepackage{{booktabs}}
\usepackage{{longtable}}
\usepackage{{array}}
\usepackage{{caption}}
\usepackage{{hyperref}}
\usepackage[numbers,sort&compress]{{natbib}}
\usepackage{{setspace}}
\usepackage{{authblk}}

\hypersetup{{colorlinks=true, linkcolor=blue, citecolor=blue, urlcolor=blue}}

\title{{A Reproducible Public-Data Benchmark of Birthweight-for-Gestational-Age Deviations and Infant/Fetal Mortality Risk}}
\author[1]{{Morsal Mubarak}}
\affil[1]{{Independent research project}}
\date{{\today}}

\begin{{document}}
\maketitle

\begin{{abstract}}
\textbf{{Background:}} Birthweight-for-gestational-age deviations, small-for-gestational-age (SGA) classifications, and large-for-gestational-age (LGA) classifications are established markers of perinatal risk, but most public analyses begin from processed tables rather than auditable record-level public-use files. The contribution tested here is whether raw NCHS public-use records can be converted into a reproducible national aggregate-cell benchmark for comparing fetal-growth deviation metrics against birth-cohort linked infant and delivery-based fetal mortality surfaces.

\textbf{{Objective:}} To build a public-data aggregate-cell benchmark using CDC WONDER aggregate exports, record-level NCHS natality files, linked birth--infant death files, fetal-death files, WHO fetal-growth charts, INTERGROWTH-21st standards, NICHD fetal-growth calculator tables, and the cited fetal-growth and BCA literature.

\textbf{{Methods:}} We streamed fixed-width NCHS public-use files directly from ZIP archives, extracted singleton gestational-age/weight/sex cells, created birth-cohort linked infant-death cells from denominator and two-year numerator files, and built national live-birth, cohort-linked infant-death, period-linked sensitivity, and delivery-based fetal-death surfaces. We fit two sex-specific expected-birthweight models: a log-cubic baseline and a direct proxy equation based on a Binary Cellular Analysis (BCA) framework described by Michaelson and coauthors, using a dimensionless biomass proxy $N^*=W/3500\mathrm{{g}}$. We derived gestational-age/birthweight aggregate-cell residuals, compared empirical p10/p90 zones with residual-based risk metrics, performed in-sample, leave-one-year-out, and temporal out-of-sample benchmarks, and aligned U.S. birthweight curves with WHO, INTERGROWTH, and NICHD reference materials. Reproducibility checks included source manifests, fixed-width field maps, count-flow tables, hash files, and a source-to-result audit trail.

\textbf{{Results:}} The extraction represented {summary['natality_records']:,.0f} natality records, {summary['linked_denominator_records']:,.0f} period linked denominator records, {summary['linked_death_records']:,.0f} period linked infant-death numerator records, {summary['cohort_denominator_records']:,.0f} cohort denominator records, {summary['cohort_death_records']:,.0f} cohort-filtered infant-death numerator records, and {summary['fetal_death_records']:,.0f} fetal-death records. Below-p10 cells had {summary['cohort_below_p10_rr']:.3f}-fold higher birth-cohort infant mortality (95\% CI {summary['cohort_below_p10_ci_low']:.3f}--{summary['cohort_below_p10_ci_high']:.3f}) and {summary['fetal_below_p10_rr']:.3f}-fold higher fetal mortality (95\% CI {summary['fetal_below_p10_ci_low']:.3f}--{summary['fetal_below_p10_ci_high']:.3f}) than p10--p90 cells. Above-p90 cells showed endpoint asymmetry: cohort infant mortality was only modestly elevated (RR {summary['cohort_above_p90_rr']:.3f}), whereas fetal mortality was more clearly elevated (RR {summary['fetal_above_p90_rr']:.3f}). In temporal validation, the BCA residual matched the log-residual model closely for cohort infant mortality (AUC {summary['temporal_cohort_bca_auc']:.3f} versus {summary['temporal_cohort_log_auc']:.3f}) and fetal mortality (AUC {summary['temporal_fetal_bca_auc']:.3f} versus {summary['temporal_fetal_log_auc']:.3f}), while remaining close to flexible birthweight-surface benchmarks.

\textbf{{Conclusions:}} This study provides a reproducible public-data aggregate-cell benchmark for testing growth metrics across cohort infant, period sensitivity, and fetal endpoints. The most interpretable new signal is endpoint-specific: above-p90 cells were more strongly associated with delivery-based fetal mortality than with birth-cohort infant mortality. The BCA proxy is best understood as a compact benchmark residual that performs similarly to a conventional log-cubic residual in held-out national data.
\end{{abstract}}

\section*{{Plain-Language Summary}}
This study converts raw public U.S. vital-statistics files into auditable maps of mortality risk by gestational age, sex, and birthweight band. Low birthweight for gestational age marked substantially higher risk in both birth-cohort linked infant mortality and delivery-based fetal mortality. High birthweight for gestational age showed a different pattern: above-p90 cells had only modestly elevated cohort infant mortality but more clearly elevated fetal mortality. A compact BCA-inspired growth proxy performed nearly the same as a standard empirical residual model in held-out years, making it useful as a benchmarked comparison equation.

\section*{{What This Study Adds}}
\begin{{itemize}}
\item It provides a public-use NCHS benchmark that starts from fixed-width natality, linked birth--infant death, and fetal-death source files rather than from preprocessed summary tables.
\item It separates birth-cohort linked infant mortality, period-linked infant mortality sensitivity, and delivery-based fetal mortality in one auditable denominator framework.
\item It compares empirical p10/p90 zones, compact log-cubic residuals, a BCA proxy residual, and flexible birthweight-surface models using temporal validation, leave-one-year-out validation, calibration summaries, and decision-curve summaries.
\item It identifies two directly supported endpoint-comparison signals: above-p90 risk is more elevated for delivery-based fetal mortality than for birth-cohort infant mortality, and the BCA proxy residual closely matches the log-cubic residual in held-out validation.
\end{{itemize}}

\section{{Introduction}}
Fetal-growth assessment remains shaped by a practical clinical and public-health problem: universal standards simplify comparison, local references may better represent the measured population, and outcome-defined curves may better identify pregnancies and infants at greatest risk \citep{{Alexander1996,Alexander1999,Oken2003,Grantz2021,Intergrowth2014,WHO2017,NICHD2015,FROGS2025}}. The central question is not whether a curve is mathematically elegant, but whether deviations from that curve separate materially different fetal and infant mortality surfaces.

The association between SGA status and adverse perinatal outcome is already established \citep{{Alexander1996,Alexander1999,Oken2003,USvsIntergrowth2015,StillbirthCentiles2024}}. The unresolved methods problem is reproducibility and denominator clarity: public NCHS files contain natality records, period-linked infant-death records, birth-cohort linked infant-death records, and fetal-death records that answer related but non-identical questions. A single growth category can therefore have different meanings depending on whether the endpoint is fetal death at delivery, infant death after live birth, or a period-linked weighted sensitivity endpoint.

This study addresses that gap by building a record-level-derived public-data benchmark that keeps those endpoint definitions separate. Each mortality surface can be traced from public fixed-width source files through field extraction, filtering, aggregation, modeling, validation, and final tables. Within that framework, the above-p90 finding is the clearest endpoint-specific result: high birthweight-for-gestational-age cells were more strongly associated with delivery-based fetal mortality than with birth-cohort infant mortality. The BCA proxy comparison is secondary. BCA refers here to a Binary Cellular Analysis framework described by Michaelson and coauthors \citep{{Gu2025BCAII,Gu2025BCAIII}}; in this study it is implemented as a scaled biomass proxy equation and benchmarked against conventional residual and birthweight-surface models.

\section{{Data}}
All analyses use public source files listed in the project manifest. The NCHS natality, linked birth--infant death, and fetal-death files were streamed directly from public-use ZIP files \citep{{NCHSVitalStats,NCHSNatality2024,NCHSLinked2024,NCHSFetal2024}}. WHO, INTERGROWTH-21st, and NICHD fetal-growth standards were extracted from downloaded public spreadsheets, PDFs, DOCX files, and calculators \citep{{Intergrowth2014,WHO2017,NICHD2015,Hadlock1984}}. Grantz and the BCA manuscripts/preprints were used as cited conceptual and literature sources rather than as outcome data \citep{{Grantz2021,Gu2025BCAII,Gu2025BCAIII}}. The provenance audit documents that reported outcome values are derived from public source files or deterministic transformations of those files.

Denominator concordance checks directly test whether the record-level parsing is internally consistent across NCHS file families. The full source inventory, CDC WONDER cross-checks, record counts, and fixed-width field map are reported in the supplement to preserve auditability without overloading the main text.

Full extraction counts describe parsed public-use records passing broad source-specific filters. Table~\ref{{tab:count_flow}} separates raw source records, singleton valid natality rows, period linked rows, user-created birth-cohort linked rows, fetal-death rows, harmonized model-ready aggregate cells, and model-comparison cells. This separation is important because infant and fetal analyses use different denominator concepts: primary infant mortality uses 2016--2023 birth-cohort linked denominator birth cells, period-linked weighted cells are retained as sensitivity checks, and fetal mortality uses 2016--2024 natality live births plus fetal deaths. The model-ready analytic cell file contains {summary['model_ready_cells']:,.0f} joined cells, including {summary['model_ready_infant_denominator_births']:,.0f} cohort-linked infant denominator births, {summary['model_ready_infant_deaths']:,.0f} cohort infant deaths, {summary['model_ready_natality_births']:,.0f} fetal-period natality births, {summary['model_ready_fetal_deaths']:,.0f} fetal deaths, and {summary['model_ready_fetal_denominator']:,.0f} fetal-denominator observations.

{data_tables_tex}

\section{{Methods}}
We restricted the primary analysis to singleton live births and singleton fetal deaths with usable sex, obstetric-estimate gestational age, and birthweight or delivery weight. Record-level fixed-width NCHS files were streamed from the original public ZIP archives and collapsed into auditable gestational-age, sex, year, and 100-g weight-band cells. In this manuscript, an aggregate cell or aggregate bin means one unique combination of year, sex, completed gestational week, and 100-g weight band, with events and denominators summed inside that cell. The primary infant endpoint used user-created birth-cohort linked files: the cohort-year denominator file was combined with numerator files from the birth year and following year after filtering deaths to infants born in the cohort year. NCHS states that birth cohort files follow infants born in a given year and are preferred for multivariate and some detailed analyses; for cohort file use, the period record weight RECWT should not be applied \citep{{NCHSLinkedWeb,NCHSLinked2024}}. Period-linked weighted infant-death cells are retained only as a sensitivity endpoint.

Fetal-death records were matched to live births in the same year, sex, gestational-age, and weight band. NCHS fetal mortality rates conventionally use fetal deaths at 20 weeks or more per 1,000 live births plus fetal deaths at 20 weeks or more \citep{{NCHSFetal2024,GregoryBarfield2024}}. The main fetal tables here are restricted to 24--42 completed weeks and estimate delivery-based, weight-band-specific mortality surfaces. This denominator is distinct from a fetuses-at-risk survival formulation \citep{{FetusesAtRisk2018}}.

Two expected-size models were fit to record-level national mean birthweight from 22--42 completed weeks. The first was the prior compact sex-specific log-cubic baseline. The second implemented a BCA age-size equation as a competing public-data proxy model. The public-data state variable was defined as a dimensionless biomass proxy, $N^*=W/3500\mathrm{{g}}$, where $W$ is birthweight or delivery weight in grams. The 3500-g denominator is a fixed scaling convention near typical term birthweight that places $N^*$ on an interpretable order-one scale; it is not treated as a biological constant. The BCA proxy model used the mitotic fraction equation $m=a^{{(N^*)^b}}$, the growth equation $dN^*/dt=(\ln 2/c)N^*a^{{(N^*)^b}}$, and the integrated age-size form
\[
t(N^*) = t_0 + \frac{{c}}{{b\ln 2}}\left(\mathrm{{Ei}}\left[\eta (N^*)^b\right]-\mathrm{{Ei}}\left[\eta\right]\right), \quad \eta=-\ln(a).
\]
Here $a$ is raised to the power $(N^*)^b$; it is not multiplied by $(N^*)^b$. Parameters were fit separately by sex, and the integrated equation was inverted numerically to obtain BCA-expected weight at each completed gestational week. The fitted offset $t_0$ absorbs gestational-age origin and the public-data scaling convention. The fitted BCA proxy parameters are reported in the supplement as public-data curve-fit parameters.

Root mean squared error (RMSE) and mean absolute percentage error (MAPE) for expected-size curves were weighted by births; log R2 was calculated on the sex-specific gestational-week mean points. Residuals were calculated as observed minus expected weight and as relative residuals scaled by expected weight for both the log-cubic and BCA proxy models. We compared empirical p10/p90 zones, residual bins, and aggregate-cell mortality models for infant and fetal mortality surfaces. For fetal-death analyses, empirical growth zones were assigned by comparing delivery-weight band midpoints with sex- and gestational-age-specific live-birth p10 and p90 thresholds, including fetal-death cells with no live births in the same year/sex/gestational-age/weight band. Growth-zone mortality summaries were restricted to 24--42 completed weeks and cells with positive denominators. Model-comparison generalized linear models were restricted to 24--42 completed weeks and cells with denominator at least 50, and excluded sparse or internally inconsistent aggregate cells, including period-linked infant-death cells where weighted deaths exceeded denominators.

Mortality rates were modeled using grouped-binomial generalized linear models with aggregate-cell death rates as the response and aggregate-cell denominators as variance weights. This is the aggregate-cell analogue of modeling events and non-events. Primary cohort infant models use unweighted linked infant deaths. Period-linked sensitivity models use RECWT and may contain non-integer weighted events, so period sensitivity likelihood metrics are interpreted as weighted grouped-binomial pseudo-likelihood benchmarks rather than likelihoods for separate persons. For model comparison, the GA-only baseline included gestational age and gestational age squared. The p10/p90, residual, BCA residual, and birthweight-surface models additionally included fetal/infant sex as a covariate. In-sample model performance was summarized with Akaike information criterion (AIC), Brier score, weighted area under the receiver operating characteristic curve (AUC), and deviance pseudo-R2, calculated as 1 minus residual deviance divided by null deviance. Weighted AUC reconstructed positive event weights and negative non-event weights from each aggregate cell. Brier scores are denominator-weighted mean squared errors and are small in absolute scale because fetal and infant deaths are rare events. Temporal validation trained cohort infant models on 2016--2020 and fetal models on 2016--2021, then evaluated cohort infant models on 2021--2023 and fetal models on 2022--2024 cells. Validation performance was summarized with denominator-weighted Brier score, weighted AUC, and validation negative two log-likelihood rather than AIC. Leave-one-year-out validation, calibration deciles, and decision-curve style net-benefit summaries are reported in the supplement. Model abbreviations are GA only, GA + p10/p90, GA + log residual, GA + BCA residual, and GA + BW surface.

Rate-ratio 95\% confidence intervals for empirical growth zones were calculated on the log-risk-ratio scale using the aggregate death counts and denominators, with the empirical p10--p90 zone as the reference. Primary infant growth-zone summaries use birth-cohort linked deaths and denominators. Period-linked weighted summaries and the sensitivity excluding period cells where weighted deaths exceed same-cell linked denominator births are reported in the supplement.

Covariate-stratified rates are included as descriptive feasibility and sensitivity results and are reported in the supplement rather than the main results. They summarize public-data strata for future adjusted work. Race/ethnicity is treated as social and clinical stratification, not as genetic explanation.

The supplement provides the complete source inventory, record counts, field map, BCA proxy-parameter table, temporal validation and sensitivity tables, leave-one-year-out validation, decision-curve summaries, infant endpoint sensitivity, residual-bin rates, covariate summaries, external-standard tables, cause-of-death summaries, a RECORD/STROBE-style reporting checklist, provenance audit, file hashes, and exact regeneration commands \citep{{STROBE2007,RECORD2015}}.

\subsection{{Ethics, Funding, Conflicts, And Data Availability}}
This study used publicly available, de-identified public-use vital statistics data and public fetal-growth standard files. It did not involve interaction with human participants or identifiable private information and did not require institutional review board approval. No external funding was received for this independent analysis. The author declares no conflicts of interest. Morsal Mubarak performed the study conception, public-data compilation, analysis design, code execution, audit-trail preparation, and manuscript drafting. All source datasets are public. Analysis scripts, processed audit CSVs, provenance audit files, SHA-256 hashes, and regeneration commands are documented in the supplement. A final GitHub, Zenodo, or OSF archive URL should be inserted before journal submission.

\section{{Results}}
The record-level extraction represented {summary['natality_records']:,.0f} natality records, {summary['linked_denominator_records']:,.0f} period linked denominator records, {summary['linked_death_records']:,.0f} period linked infant-death numerator records, {summary['cohort_denominator_records']:,.0f} cohort denominator records, {summary['cohort_death_records']:,.0f} cohort-filtered infant-death numerator records, and {summary['fetal_death_records']:,.0f} fetal-death records. Table~\ref{{tab:count_flow}} shows how those source records move into singleton valid rows, cohort infant-death counts, harmonized model-ready cells, and model-comparison cells. Figure~\ref{{fig:record_density}} shows the singleton live-birth density extracted from record-level NCHS files. Sex-specific modeling is required because a pooled curve would systematically misclassify male and female births in opposite directions, especially at later gestational ages.

{result_tables_tex}

\subsection{{Primary Mortality Signals}}
Below-p10 cells showed the strongest direct mortality gradient: {summary['cohort_below_p10_rr']:.3f}-fold higher birth-cohort linked infant mortality and {summary['fetal_below_p10_rr']:.3f}-fold higher fetal mortality than the empirical p10--p90 reference band. This result is consistent with prior literature on SGA risk. Its role in this study is to validate that the raw-file parsing, denominator lineage, and aggregate-cell construction reproduce a known national mortality pattern before more specific endpoint comparisons are interpreted.

Above-p90 cells showed a more distinctive endpoint pattern. Cohort infant mortality was only modestly elevated above p90 (RR {summary['cohort_above_p90_rr']:.3f}), whereas fetal mortality was more clearly elevated (RR {summary['fetal_above_p90_rr']:.3f}). This asymmetry is the clearest new descriptive signal from the benchmark: a high-weight-for-gestational-age cell does not carry the same observed risk profile in delivery-based fetal mortality that it carries in birth-cohort infant mortality. That finding illustrates why fetal and infant denominators should be analyzed separately rather than collapsed into a single growth-zone interpretation.

\subsection{{BCA Proxy Benchmarking And Validation}}
The close fit of the expected-size curves shows that low-parameter curves can represent the national mean birthweight trajectory. The validation question was whether deviations from those curves sort aggregate cells into materially different mortality risk.

In the in-sample aggregate-cell model comparison, the BCA proxy residual model performed similarly to the log-cubic residual model and remained close to the flexible birthweight-surface model. Temporal validation preserved this pattern: BCA and log residuals had nearly identical weighted AUCs for cohort infant death ({summary['temporal_cohort_bca_auc']:.3f} versus {summary['temporal_cohort_log_auc']:.3f}) and fetal death ({summary['temporal_fetal_bca_auc']:.3f} versus {summary['temporal_fetal_log_auc']:.3f}). This equivalence is useful because it shows that a compact, biologically motivated proxy can be evaluated transparently against a purely empirical residual model using the same national public-data benchmark.

\subsection{{Calibration, Decision-Curve, And Descriptive Stratification Signals}}
In held-out temporal validation, the highest predicted-risk decile of the BCA residual model contained {summary['cohort_bca_top_decile_capture']:.1%} of cohort infant deaths and {summary['fetal_bca_top_decile_capture']:.1%} of fetal deaths. Decision-curve summaries in the supplement show positive net-benefit signals for BCA residual and birthweight-surface models at 5 and 10 deaths per 1,000 thresholds, with similar results across the compact and flexible model families.

The covariate-stratified tables also show a descriptive social-stratification signal. Non-Hispanic Black cells had {summary['cohort_nh_black_rate']:.3f} cohort infant deaths per 1,000 denominator births versus {summary['cohort_nh_white_rate']:.3f} for non-Hispanic White cells (descriptive RR {summary['cohort_nh_black_rr']:.3f}), and {summary['fetal_nh_black_rate']:.3f} fetal deaths per 1,000 fetal-denominator observations versus {summary['fetal_nh_white_rate']:.3f} for non-Hispanic White cells (descriptive RR {summary['fetal_nh_black_rr']:.3f}). Race/ethnicity is treated as a social and clinical stratification variable, not as genetic explanation.

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.92\linewidth]{{figures/fig1_record_live_birth_density.png}}
\caption{{Record-level singleton live-birth density by gestational age and birthweight band. The color scale is $\log_{{10}}(\mathrm{{live\ births}}+1)$, so higher-color cells represent more live births.}}
\label{{fig:record_density}}
\end{{figure}}

External-standard comparisons are provided in the supplement. They are included only to show that the framework can ingest and align WHO and INTERGROWTH standards with U.S. public vital-statistics outputs; they are not intended to rank fetal-growth standards clinically.

\subsection{{Outcome Surfaces}}
The birth-cohort linked infant-death and fetal-death surfaces show that risk is structured jointly by gestational age and weight. Because public aggregate data do not observe ongoing pregnancies at each gestational week, the fetal-death surface should be interpreted as a delivery-based, weight-band-specific mortality surface, not as a true prospective fetal survival hazard or fetuses-at-risk hazard. The fetal-death denominator is an approximate aggregate denominator based on fetal deaths plus matched live births in the same year, sex, gestational-age, and weight band.

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.92\linewidth]{{figures/fig3_infant_mortality_surface_record_level.png}}
\caption{{Record-level birth-cohort linked infant mortality surface, 2016--2023 cohorts. The color scale is $\log_{{10}}(\mathrm{{infant\ deaths\ per\ 1,000}}+0.01)$, so color differences represent log-transformed mortality rates.}}
\label{{fig:infant_surface}}
\end{{figure}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.92\linewidth]{{figures/fig4_fetal_mortality_surface_record_level.png}}
\caption{{Fetal mortality surface using fetal deaths divided by fetal deaths plus matched live births, 2016--2024. The color scale is $\log_{{10}}(\mathrm{{fetal\ deaths\ per\ 1,000}}+0.01)$, so color differences represent log-transformed delivery-weight/gestational-age mortality rates.}}
\label{{fig:fetal_surface}}
\end{{figure}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.82\linewidth]{{figures/fig5_growth_zone_rate_ratios.png}}
\caption{{Mortality rate ratios by empirical growth zone, with p10--p90 as the reference zone. Ninety-five percent confidence intervals are reported in Table~\ref{{tab:zone_rate_ratios}}.}}
\label{{fig:zone_rr}}
\end{{figure}}

\section{{Discussion}}
This study shows that raw public NCHS vital-statistics files can be converted into a transparent national benchmark for fetal-growth deviation metrics. The known below-p10 mortality gradient functions as an internal validity check: the pipeline recovers a well-established perinatal risk pattern from fixed-width source files, cohort-linked infant-death records, and fetal-death records while keeping denominator definitions explicit.

The more informative result is the above-p90 asymmetry. Large-for-gestational-age cells had only a small elevation in birth-cohort infant mortality but a clearer elevation in delivery-based fetal mortality. This finding changes how the public-data surface should be read: high birthweight-for-gestational-age is not a single endpoint-neutral category. Its meaning depends on whether the question concerns fetal death at delivery, infant death after live birth, or a weighted period-linked sensitivity endpoint.

The BCA proxy comparison is a stress test of the benchmark rather than the central epidemiologic claim. The proxy residual matched the log-cubic residual closely in temporal validation and remained near the flexible birthweight-surface benchmark. The result is best interpreted as benchmark equivalence: a compact equation derived from a biological growth framework can be evaluated reproducibly against conventional empirical alternatives in national public data.

The strongest use of this framework is methodological. It provides a traceable way to test growth metrics, denominator definitions, temporal validation designs, and calibration summaries before applying them to clinical prediction or mechanistic interpretation. The same framework can also support future adjusted models, longitudinal ultrasound validation, and subgroup analyses that are outside the present aggregate-cell design.

\section{{Limitations}}
The findings should be interpreted within the limits of public-use vital-statistics data. The BCA implementation is a public-data proxy equation using endpoint birthweight scaled to $N^*=W/3500\mathrm{{g}}$; it is not a literal cell-count measurement, mitotic-fraction measurement, or mechanistic validation of fetal growth biology, and it is not evidence of cellular mechanism. The BCA proxy is not shown to replace conventional standards clinically. Birthweight is endpoint size rather than longitudinal growth velocity. The fetal-death risk surface uses a delivery-based aggregate denominator, not a true prospective fetuses-at-risk denominator or fetal survival hazard; it is also restricted to cells with usable delivery weight and gestational age. Public-use data granularity and CDC WONDER suppression/privacy rules limit small-cell analyses; the pipeline therefore aggregates to stable cells and avoids treating suppressed or sparse cells as publishable individual-level evidence. Record-level covariate rates are descriptive and do not establish causality. The cohort linked infant-death analysis is aggregate-cell benchmarking rather than individual-level causal modeling; fuller individual covariate adjustment and longitudinal ultrasound validation remain next-stage analyses. Gestational age, birthweight, congenital anomalies, maternal disease, delivery timing, and medical intervention are interdependent.

\section{{Conclusion}}
Record-level-derived U.S. public vital-statistics aggregate cells can be assembled into auditable fetal and birth-cohort linked infant mortality surfaces. The framework reproduces the established below-p10 mortality gradient and identifies an endpoint-specific above-p90 asymmetry in which fetal mortality is more elevated than birth-cohort infant mortality. Compact deviations from expected birthweight-for-gestational-age, including a BCA proxy residual, are computable and outcome-associated within this benchmark. The next scientific step is to test these public-data signals with deeper covariate adjustment and longitudinal fetal biometry.

\bibliographystyle{{unsrtnat}}
\bibliography{{references}}
\end{{document}}
"""
    (ROOT / "manuscript" / "expanded_report.tex").write_text(report, encoding="utf-8")
    (ROOT / "manuscript" / "main.tex").write_text(report, encoding="utf-8")

    supplement_inputs = [
        "expanded_table_data_inventory",
        "expanded_table_wonder_export_inventory",
        "expanded_table_record_counts_by_file",
        "expanded_table_count_flow",
        "expanded_table_fixed_width_field_map",
        "expanded_table_denominator_concordance",
        "expanded_table_bca_proxy_parameters",
        "expanded_table_temporal_validation",
        "expanded_table_temporal_calibration_deciles",
        "expanded_table_temporal_train_curve_sensitivity",
        "expanded_table_leave_one_year_out_validation",
        "expanded_table_temporal_decision_curve",
        "expanded_table_year_fixed_effect_sensitivity",
        "expanded_table_reporting_checklist",
        "expanded_table_infant_endpoint_comparison",
        "expanded_table_infant_period_weight_sensitivity",
        "expanded_table_residual_bins",
        "expanded_table_covariate_bmi",
        "expanded_table_covariate_conditions",
        "expanded_table_covariate_race_ethnicity",
        "expanded_table_external_efw_comparison",
        "expanded_table_biometry_standards",
        "expanded_table_correlation_summary",
        "expanded_table_age_at_infant_death",
        "expanded_table_infant_cause_recodes",
        "expanded_table_fetal_initiating_causes",
        "expanded_table_source_pdf_inventory",
    ]
    supplement_tables = "\n".join(f"\\input{{tables/{name.replace('expanded_', '')}.tex}}" for name in supplement_inputs)
    supplement = rf"""\documentclass[11pt]{{article}}
\usepackage[margin=0.85in]{{geometry}}
\usepackage{{graphicx}}
\usepackage{{caption}}
\usepackage{{booktabs}}
\usepackage{{longtable}}
\usepackage{{array}}
\usepackage{{hyperref}}
\usepackage[numbers,sort&compress]{{natbib}}

\title{{Supplementary Data Files For The Expanded Public-Data Fetal Growth Analysis}}
\author{{Morsal Mubarak}}
\date{{\today}}

\begin{{document}}
\maketitle

\section{{Supplementary Tables}}
{supplement_tables}

\section{{Supplementary Figures}}
\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.92\linewidth]{{figures/fig6_covariate_rate_ratios.png}}
\caption{{Selected descriptive covariate-specific mortality rate ratios. Race/ethnicity is treated as a social and clinical stratification variable, not a genetic explanation. These are not adjusted or causal estimates.}}
\label{{suppfig:covariates}}
\end{{figure}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.92\linewidth]{{figures/fig2_us_growth_vs_external_efw.png}}
\caption{{Record-level U.S. birthweight curves, log-cubic expected-size curves, BCA proxy expected-size curves, and WHO/INTERGROWTH estimated fetal-weight references. Birthweight at delivery and ultrasound EFW are not identical; this figure is a reference-alignment and model-comparison check, not a claim of interchangeability or a clinical ranking of standards.}}
\label{{suppfig:external_efw}}
\end{{figure}}

\begin{{figure}}[htbp]
\centering
\includegraphics[width=0.88\linewidth]{{figures/fig7_external_standard_differences.png}}
\caption{{Differences between external fetal-weight reference medians and U.S. birthweight medians at selected gestational ages. This figure is a reference-alignment check, not a clinical ranking of standards.}}
\label{{suppfig:standard_diffs}}
\end{{figure}}

\clearpage
\section{{Data Authenticity}}
The expanded analysis uses public source files and generated aggregate analysis
tables. No simulated or invented outcome data are used.

Data authenticity audit:
\begin{{verbatim}}
docs/provenance/expanded_data_authenticity_audit.md
\end{{verbatim}}

SHA-256 hashes:
\begin{{verbatim}}
docs/provenance/expanded_analysis_hashes_sha256.txt
\end{{verbatim}}

\section{{Reproducibility}}
The expanded analysis is regenerated with:
\begin{{verbatim}}
python3 scripts/run_expanded_public_data_analysis.py
\end{{verbatim}}
The stage-1 WONDER analysis is regenerated with:
\begin{{verbatim}}
python3 scripts/run_wonder_analysis.py
\end{{verbatim}}
ZIP integrity is checked with:
\begin{{verbatim}}
python3 scripts/check_zip_integrity.py
\end{{verbatim}}

\bibliographystyle{{unsrtnat}}
\bibliography{{references}}
\end{{document}}
"""
    (ROOT / "manuscript" / "expanded_supplement.tex").write_text(supplement, encoding="utf-8")
    (ROOT / "manuscript" / "supplement.tex").write_text(supplement, encoding="utf-8")


def write_summary(summary: dict[str, float]) -> None:
    lines = ["# Expanded Public-Data Analysis Summary", ""]
    for key, value in summary.items():
        if isinstance(value, (int, float)) and abs(value) >= 1000:
            lines.append(f"- {key}: {value:,.0f}")
        else:
            lines.append(f"- {key}: {value}")
    (ROOT / "outputs" / "expanded_analysis_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (ROOT / "outputs" / "expanded_analysis_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_clean_hashes(paths: list[tuple[str, Path]]) -> str:
    rows = []
    for alias, path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(f"{digest}  {alias}")
    text = "\n".join(rows) + "\n"
    (PROVENANCE / "expanded_analysis_hashes_sha256.txt").write_text(text, encoding="utf-8")
    return text


def main() -> None:
    frames = parse_record_level_sources(force=False)
    cohort_frames = parse_cohort_linked_sources(force=False)
    frames.update(cohort_frames)
    frames["source_record_counts"] = pd.concat(
        [frames["source_record_counts"], frames["cohort_source_record_counts"]],
        ignore_index=True,
        sort=False,
    )
    refs = extract_reference_standards()
    pdfs = source_pdf_inventory()
    wonder = wonder_exports_inventory()

    growth = growth_summary(frames["natality_core"])
    growth_curve, fit = fit_growth_curves(growth)
    surfaces = build_risk_surfaces(frames, growth_curve)
    model_ready_cells = write_requested_processed_csvs(growth_curve, surfaces)
    zone_risk = summarize_zone_risk(surfaces["infant_surface"], surfaces["fetal_surface"])
    infant_sensitivity = infant_period_weight_sensitivity(surfaces["period_infant_surface"])
    residual_bins = summarize_residual_bins(surfaces["infant_surface"], surfaces["fetal_surface"])
    correlations = correlation_table(surfaces["infant_surface"], surfaces["fetal_surface"])
    models = model_comparison(surfaces["infant_surface"], surfaces["fetal_surface"])
    year_sensitivity = year_fixed_effect_sensitivity(surfaces["infant_surface"], surfaces["fetal_surface"])
    temporal_models = temporal_validation(surfaces["infant_surface"], surfaces["fetal_surface"])
    temporal_calibration = temporal_calibration_table(surfaces["infant_surface"], surfaces["fetal_surface"])
    temporal_curve_sensitivity = temporal_train_curve_sensitivity(frames)
    leave_one_year_out = leave_one_year_out_validation(surfaces["infant_surface"], surfaces["fetal_surface"])
    temporal_decision_curve = temporal_decision_curve_table(surfaces["infant_surface"], surfaces["fetal_surface"])
    infant_endpoint_compare = infant_endpoint_comparison(surfaces["infant_surface"], surfaces["period_infant_surface"])
    cov_rates = covariate_rates(frames)
    standard_comp = standard_comparison_table(growth_curve, refs)

    growth.to_csv(TABLES / "expanded_table_growth_curve_summary.csv", index=False)
    growth_curve.to_csv(TABLES / "expanded_table_growth_curve_fitted.csv", index=False)
    growth.to_parquet(PROCESSED / "expanded_growth_curve_summary.parquet", index=False)
    growth_curve.to_parquet(PROCESSED / "expanded_growth_curve_fitted.parquet", index=False)
    cov_rates.to_parquet(PROCESSED / "expanded_covariate_rates.parquet", index=False)

    inventory = make_table_outputs(
        frames,
        model_ready_cells,
        growth_curve,
        fit,
        zone_risk,
        infant_sensitivity,
        residual_bins,
        correlations,
        models,
        year_sensitivity,
        temporal_models,
        temporal_calibration,
        temporal_curve_sensitivity,
        leave_one_year_out,
        temporal_decision_curve,
        infant_endpoint_compare,
        cov_rates,
        refs,
        standard_comp,
        pdfs,
        wonder,
    )
    plot_all(
        growth_curve,
        surfaces["natality_metrics"],
        surfaces["infant_surface"],
        surfaces["fetal_surface"],
        zone_risk,
        cov_rates,
        refs,
        standard_comp,
        pdfs,
    )
    mirror_clean_figure_names()

    source_counts = frames["source_record_counts"]
    summary = {
        "natality_records": float(source_counts.loc[source_counts["source"] == "NCHS natality", "records"].sum()),
        "linked_denominator_records": float(source_counts.loc[source_counts["source"] == "NCHS linked denominator", "records"].sum()),
        "linked_death_records": float(source_counts.loc[source_counts["source"] == "NCHS linked infant death numerator", "records"].sum()),
        "cohort_denominator_records": float(source_counts.loc[source_counts["source"] == "NCHS cohort linked denominator", "records"].sum()),
        "cohort_death_records": float(source_counts.loc[source_counts["source"] == "NCHS cohort infant death numerator", "analysis_records"].sum()),
        "fetal_death_records": float(source_counts.loc[source_counts["source"] == "NCHS fetal death", "records"].sum()),
        "singleton_births": float(frames["natality_core"]["births"].sum()),
        "cohort_infant_deaths": float(frames["cohort_infant_deaths_core"]["cohort_infant_deaths"].sum()),
        "period_infant_deaths_weighted": float(frames["linked_infant_deaths_core"]["infant_deaths_weighted"].sum()),
        "fetal_deaths": float(frames["fetal_core"]["fetal_deaths"].sum()),
        "model_ready_cells": float(len(model_ready_cells)),
        "model_ready_natality_births": float(model_ready_cells["natality_births"].fillna(0).sum()),
        "model_ready_infant_denominator_births": float(model_ready_cells["infant_denominator_births"].fillna(0).sum()),
        "model_ready_infant_deaths": float(model_ready_cells["infant_deaths"].fillna(0).sum()),
        "model_ready_fetal_deaths": float(model_ready_cells["fetal_deaths"].fillna(0).sum()),
        "model_ready_fetal_denominator": float(model_ready_cells["denominator_births_plus_fetal_deaths"].fillna(0).sum()),
        "external_reference_rows": float(sum(len(v) for v in refs.values())),
        "source_pdf_count": float(len(pdfs)),
        "source_pdf_pages": float(pdfs["pages"].fillna(0).sum()),
        "inventory_rows": float(len(inventory)),
    }

    def _zone_value(outcome: str, zone: str, column: str) -> float:
        match = zone_risk[(zone_risk["outcome"] == outcome) & (zone_risk["growth_zone"] == zone)]
        return float(match.iloc[0][column])

    def _temporal_value(outcome: str, model: str, column: str) -> float:
        match = temporal_models[(temporal_models["outcome"] == outcome) & (temporal_models["model"] == model)]
        return float(match.iloc[0][column])

    def _race_value(outcome: str, level: str, column: str) -> float:
        match = cov_rates[
            (cov_rates["covariate"] == "race_hisp")
            & (cov_rates["outcome"] == outcome)
            & (cov_rates["level"] == level)
        ]
        return float(match.iloc[0][column])

    def _high_decile_capture(outcome: str, model: str) -> float:
        match = temporal_calibration[
            (temporal_calibration["outcome"] == outcome)
            & (temporal_calibration["model"] == model)
        ]
        total_events = float(match["observed_events"].sum())
        top_events = float(match.loc[match["calibration_decile"] == 10, "observed_events"].sum())
        return top_events / total_events

    summary.update(
        {
            "cohort_below_p10_rr": _zone_value("Cohort infant death", "Below empirical p10", "rate_ratio_vs_p10_p90"),
            "cohort_below_p10_ci_low": _zone_value("Cohort infant death", "Below empirical p10", "rr_95ci_lower"),
            "cohort_below_p10_ci_high": _zone_value("Cohort infant death", "Below empirical p10", "rr_95ci_upper"),
            "fetal_below_p10_rr": _zone_value("Fetal death", "Below empirical p10", "rate_ratio_vs_p10_p90"),
            "fetal_below_p10_ci_low": _zone_value("Fetal death", "Below empirical p10", "rr_95ci_lower"),
            "fetal_below_p10_ci_high": _zone_value("Fetal death", "Below empirical p10", "rr_95ci_upper"),
            "cohort_above_p90_rr": _zone_value("Cohort infant death", "Above empirical p90", "rate_ratio_vs_p10_p90"),
            "fetal_above_p90_rr": _zone_value("Fetal death", "Above empirical p90", "rate_ratio_vs_p10_p90"),
            "temporal_cohort_log_auc": _temporal_value("Cohort infant death", "GA + log residual", "validation_weighted_auc"),
            "temporal_cohort_bca_auc": _temporal_value("Cohort infant death", "GA + BCA residual", "validation_weighted_auc"),
            "temporal_cohort_bw_auc": _temporal_value("Cohort infant death", "GA + BW surface", "validation_weighted_auc"),
            "temporal_fetal_log_auc": _temporal_value("Fetal death", "GA + log residual", "validation_weighted_auc"),
            "temporal_fetal_bca_auc": _temporal_value("Fetal death", "GA + BCA residual", "validation_weighted_auc"),
            "temporal_fetal_bw_auc": _temporal_value("Fetal death", "GA + BW surface", "validation_weighted_auc"),
            "cohort_nh_black_rr": _race_value("Cohort infant death", "NH Black", "rate_ratio_vs_reference"),
            "cohort_nh_black_rate": _race_value("Cohort infant death", "NH Black", "rate_per_1000"),
            "cohort_nh_white_rate": _race_value("Cohort infant death", "NH White", "rate_per_1000"),
            "fetal_nh_black_rr": _race_value("Fetal death", "NH Black", "rate_ratio_vs_reference"),
            "fetal_nh_black_rate": _race_value("Fetal death", "NH Black", "rate_per_1000"),
            "fetal_nh_white_rate": _race_value("Fetal death", "NH White", "rate_per_1000"),
            "cohort_bca_top_decile_capture": _high_decile_capture("Cohort infant death", "GA + BCA residual"),
            "fetal_bca_top_decile_capture": _high_decile_capture("Fetal death", "GA + BCA residual"),
        }
    )
    write_summary(summary)
    write_expanded_latex(summary)

    write_clean_hashes(
        [
            ("data/processed/expanded_nchs_natality_core.parquet", PROCESSED / "expanded_nchs_natality_core.parquet"),
            ("data/processed/expanded_nchs_cohort_denominator_core.parquet", PROCESSED / "expanded_nchs_cohort_denominator_core.parquet"),
            ("data/processed/expanded_nchs_cohort_infant_deaths_core.parquet", PROCESSED / "expanded_nchs_cohort_infant_deaths_core.parquet"),
            ("data/processed/expanded_nchs_linked_infant_deaths_core.parquet", PROCESSED / "expanded_nchs_linked_infant_deaths_core.parquet"),
            ("data/processed/expanded_nchs_fetal_deaths_core.parquet", PROCESSED / "expanded_nchs_fetal_deaths_core.parquet"),
            ("scripts/run_expanded_public_data_analysis.py", ROOT / "scripts" / "run_expanded_public_data_analysis.py"),
            ("manuscript/main.tex", ROOT / "manuscript" / "main.tex"),
            ("manuscript/supplement.tex", ROOT / "manuscript" / "supplement.tex"),
        ]
    )
    print((ROOT / "outputs" / "expanded_analysis_summary.md").read_text())


if __name__ == "__main__":
    main()
