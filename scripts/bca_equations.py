#!/usr/bin/env python3
"""BCA fetal-growth equation helpers for public-data analysis.

The public vital-statistics pipeline cannot observe literal cell counts. These
helpers therefore use a documented dimensionless biomass proxy,

    N* = weight_g / W_REF_G,

and fit the BCA age-size equation as a competing expected-size curve.
The implementation is intentionally phenomenological and is used only for
public-data curve/residual comparison.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import optimize, special


LN2 = math.log(2.0)
BCA_WEIGHT_REF_G = 3500.0


@dataclass(frozen=True)
class BCAParameters:
    """Fitted BCA proxy parameters.

    eta is -log(a), so a = exp(-eta) and 0 < a < 1.
    c_weeks is in completed-week units because the public NCHS files provide
    completed gestational weeks rather than exact gestational age in days.
    t0_weeks absorbs the gestational-age origin and the N* scaling convention.
    """

    eta: float
    b: float
    c_weeks: float
    t0_weeks: float
    w_ref_g: float = BCA_WEIGHT_REF_G

    @property
    def a(self) -> float:
        return float(math.exp(-self.eta))

    def as_optimizer_vector(self) -> np.ndarray:
        return np.array(
            [math.log(self.eta), math.log(self.b), math.log(self.c_weeks), self.t0_weeks],
            dtype=float,
        )


def parameters_from_optimizer_vector(theta: np.ndarray, w_ref_g: float = BCA_WEIGHT_REF_G) -> BCAParameters:
    return BCAParameters(
        eta=float(math.exp(theta[0])),
        b=float(math.exp(theta[1])),
        c_weeks=float(math.exp(theta[2])),
        t0_weeks=float(theta[3]),
        w_ref_g=float(w_ref_g),
    )


def mitotic_fraction(n_star: np.ndarray | float, params: BCAParameters) -> np.ndarray:
    """Return m = a^(N*^b) for the dimensionless biomass proxy."""

    n = np.clip(np.asarray(n_star, dtype=float), 1e-9, None)
    return np.exp(-params.eta * np.power(n, params.b))


def growth_rate(n_star: np.ndarray | float, params: BCAParameters) -> np.ndarray:
    """Return dN*/dt = (ln 2 / c) * N* * a^(N*^b)."""

    n = np.clip(np.asarray(n_star, dtype=float), 1e-9, None)
    return (LN2 / params.c_weeks) * n * mitotic_fraction(n, params)


def integrated_age_size(n_star: np.ndarray | float, params: BCAParameters, n_ref: float = 1.0) -> np.ndarray:
    """Return completed-week age implied by the integrated BCA age-size form.

    BCA age-size form:

        t(N) = c/(b ln 2) * { Ei[-N^b ln(a)] - Ei[-ln(a)] }

    Here eta = -ln(a), so the evaluated exponential-integral arguments are
    eta * N*^b and eta * n_ref^b. A fitted t0 offset is added because the public
    data use completed gestational weeks and N* is a birthweight proxy.
    """

    n = np.clip(np.asarray(n_star, dtype=float), 1e-9, None)
    z = params.eta * np.power(n, params.b)
    z_ref = params.eta * (n_ref**params.b)
    with np.errstate(over="ignore", invalid="ignore"):
        value = params.t0_weeks + params.c_weeks / (params.b * LN2) * (special.expi(z) - special.expi(z_ref))
    return np.asarray(value, dtype=float)


def _fit_residuals(theta: np.ndarray, n_obs: np.ndarray, ga_obs: np.ndarray, weights: np.ndarray) -> np.ndarray:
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
    """Fit BCA proxy parameters to sex-specific GA mean birthweights."""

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
                _fit_residuals,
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
    """Numerically invert the BCA age-size equation for N* at a gestational week."""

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

    # Fallback for edge weeks or unusual parameter values. This preserves a
    # finite expected curve while making any poor fit visible in RMSE/MAPE.
    objective = lambda n_value: abs(f(float(n_value)))
    result = optimize.minimize_scalar(objective, bounds=(n_min, n_max), method="bounded", options={"xatol": 1e-8})
    return float(result.x)


def predict_bca_weight(ga_week: np.ndarray, params: BCAParameters) -> np.ndarray:
    """Return BCA expected weight in grams at completed gestational weeks."""

    ga = np.asarray(ga_week, dtype=float)
    n_pred = np.array([invert_age_to_n(float(g), params) for g in ga], dtype=float)
    return n_pred * params.w_ref_g
