# BCA Proxy Growth Model: Derivation, Assumptions, and Limits

This note documents the biological motivation and explicit derivation of the
Binary Cellular Analysis (BCA) proxy growth equation used in the public-data
benchmark, and states precisely what the public-data implementation can and
cannot claim. It exists so that reviewers can evaluate the BCA component as a
biologically motivated, parsimonious growth model rather than as an opaque
curve fit or a relabelled birthweight.

## 1. Biological motivation

Cellular growth of a proliferating tissue can be described by a population in
which a fraction of cells remain mitotically active while the active fraction
declines as the tissue matures. Let `N` denote a dimensionless biomass state
(a normalized proxy for accumulated fetal mass), and let `m(N)` denote the
mitotically active fraction at biomass `N`. A standard saturating-decline form
for the active fraction is

```
m(N) = a^(N^b),    0 < a < 1,   b > 0
```

so that `m -> 1` as `N -> 0` (early, highly proliferative tissue) and `m`
declines toward `0` as `N` grows (maturation / differentiation). The parameter
`a` sets the overall decline scale and `b` sets how sharply the active fraction
falls as mass accumulates.

## 2. Growth dynamics

If biomass accrual is proportional to the active fraction and to current mass,
with a doubling-time constant `c`, then

```
dN/dt = (ln 2 / c) * N * a^(N^b)
```

This is a separable ordinary differential equation. Separating variables,

```
integral [ a^(-N^b) / N ] dN = (ln 2 / c) * t + const
```

With the substitution `u = N^b` and `eta = -ln(a) > 0`, the left side reduces to
an exponential-integral form, giving the closed-form age-size relation

```
t(N) = t0 + (c / (b ln 2)) * ( Ei[eta * N^b] - Ei[eta * N_ref^b] )
```

where `Ei` is the exponential integral and `t0` absorbs the gestational-age
origin. This is the integrated BCA age-size equation implemented in
[`scripts/bca_equations.py`](../scripts/bca_equations.py)
(`integrated_age_size`). Expected weight at a completed gestational week is
obtained by numerically inverting `t(N)` for `N` and rescaling to grams.

## 3. Public-data proxy mapping

The public vital-statistics files record endpoint birthweight, not longitudinal
biomass. We therefore define the dimensionless state as a **biomass proxy**

```
N* = W / W_REF,   W_REF = 3500 g
```

where `W` is birthweight (or delivery weight) in grams. `W_REF` is a fixed
scaling convention near typical term birthweight chosen so that `N*` is on an
order-one scale. It is **not** a fitted or biological constant.

### W_REF is a convention, not a tuned parameter

Because the integrated equation contains an additive offset `t0` and the
multiplicative constant `c`, a change in `W_REF` is exactly absorbed by the
fitted offset and scale. The diagnostic table
`expanded_table_bca_wref_sensitivity` confirms this empirically: refitting the
model across `W_REF in {3000, 3250, 3500, 3750, 4000} g` leaves the
births-weighted RMSE and MAPE unchanged to within numerical tolerance
(maximum RMSE spread on the order of 1e-5 g). This pre-empts the criticism that
the 3500 g denominator is a tuned degree of freedom.

## 4. Why BCA is not a reparameterization of birthweight

A linear reparameterization of birthweight (for example, dividing by a constant)
would produce an expected-weight curve identical in shape to the log-cubic
baseline. It does not. The diagnostic table `expanded_table_bca_tail_divergence`
shows structured, non-linear differences between the BCA and log-cubic expected
curves that are largest at the gestational-age extremes (several percent within
the 24-42 week analysis window, and growing sharply in extrapolation beyond it),
because the exponential-integral age-size law imposes a different curvature than
a cubic polynomial in log space. The two models therefore encode different
biological priors about how growth decelerates near term.

## 5. What the BCA implementation claims and does not claim

**Claims (supported):**

- The BCA age-size law is a compact, biologically motivated expected-size curve
  that fits national mean birthweight-for-gestational-age closely.
- Its residual (observed minus BCA-expected weight) is an outcome-associated
  growth-deviation metric.
- In held-out temporal validation it performs comparably to a conventional
  log-cubic residual and close to a flexible birthweight-surface model
  (see `expanded_table_auc_difference_bootstrap`); differences are
  statistically detectable but practically negligible. The honest headline is
  benchmark **equivalence with a biological prior**, with a small advantage in
  the preterm tail (`expanded_table_bca_tail_discrimination`).

**Does not claim (out of scope for public data):**

- It is **not** a measurement of literal cell counts, mitotic fractions, or any
  cellular quantity.
- It is **not** a mechanistic validation of fetal growth biology.
- It is **not** a clinical replacement for established growth standards.
- The proxy uses endpoint size, not longitudinal growth velocity.

## 6. Reproducibility

All BCA parameters, W_REF sensitivity values, tail divergence, and tail
discrimination metrics are regenerated by:

```bash
python3 scripts/run_bca_diagnostics.py
```

and are consumed by the manuscript claim verifier. The equations themselves are
unit-tested implicitly through the fit diagnostics in the table outputs.
