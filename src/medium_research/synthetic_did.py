"""Synthetic difference-in-differences for one treated unit.

Implements the estimator of Arkhangelsky, Athey, Hirshberg, Imbens and Wager
(2021, American Economic Review 111(12)) for a single treated unit observed
with a set of donor units over a window of periods. The first `pre_periods`
periods are untreated; the effect is averaged over the chosen post periods.

Unit weights solve

    minimise sum_t (omega0 + sum_j omega_j Y_jt - Y_1t)^2 + zeta^2 T_pre ||omega||^2

over pre periods, with omega on the simplex and omega0 free. Time weights solve

    minimise sum_j (lambda0 + sum_t lambda_t Y_jt - mean_post Y_j)^2 + zeta_l^2 N_co ||lambda||^2

over donors, with lambda on the simplex over pre periods and lambda0 free.
The regularisation is zeta = (N_tr T_post)^(1/4) sigma, with sigma the standard
deviation of first differences of donor outcomes in the pre-period, and
zeta_l = 1e-6 sigma. Intercepts are removed by centring, and each problem is
solved exactly with the active-set solver of `synthetic_control.simplex_weights`
on a ridge-augmented design.

The effect is

    tau = (mean_post Y_1 - sum_t lambda_t Y_1t)
          - sum_j omega_j (mean_post Y_j - sum_t lambda_t Y_jt)

and the period gaps g(t) = (Y_1t - lambda'Y_1,pre) - sum_j omega_j (Y_jt - lambda'Y_j,pre)
average to tau over the post periods. Inference is by placebo in space: each
donor in turn is treated as the treated unit, using the other donors only.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from medium_research.synthetic_control import SyntheticControlError, simplex_weights


@dataclass(frozen=True, slots=True)
class SyntheticDiDFit:
    """A synthetic difference-in-differences fit for one treated unit."""

    unit_weights: dict[str, float]
    unit_intercept: float
    time_weights: tuple[float, ...]
    post_periods: tuple[int, ...]
    tau: float
    gaps: tuple[float, ...]
    zeta: float
    sigma: float
    pre_rmse: float


@dataclass(frozen=True, slots=True)
class PlaceboSummary:
    """Placebo-in-space estimates, their standard error and the rank of the treated effect."""

    estimates: dict[str, float]
    standard_error: float
    rank: int
    p_value: float


def _check(treated: Sequence[float], donors: Mapping[str, Sequence[float]], pre: int) -> int:
    periods = len(treated)
    if len(donors) < 2:
        raise SyntheticControlError("Need at least two donors")
    if pre < 2 or pre >= periods:
        raise SyntheticControlError("Need at least two pre periods and one post period")
    for name, path in donors.items():
        if len(path) != periods:
            raise SyntheticControlError(f"Donor {name} does not match the treated length")
    for value in (*treated, *(v for path in donors.values() for v in path)):
        if not math.isfinite(value):
            raise SyntheticControlError("Outcomes must be finite")
    return periods


def _ridge_augment(
    target: Sequence[float], columns: Sequence[Sequence[float]], penalty: float
) -> tuple[list[float], list[list[float]]]:
    """Append sqrt(penalty) times the identity to the design so least squares adds a ridge."""
    scale = math.sqrt(penalty)
    count = len(columns)
    augmented = [
        [*column, *(scale if k == j else 0.0 for k in range(count))]
        for j, column in enumerate(columns)
    ]
    return [*target, *([0.0] * count)], augmented


def noise_level(donors: Sequence[Sequence[float]], pre: int) -> float:
    """Standard deviation of first differences of donor outcomes over the pre-period."""
    diffs = [path[t] - path[t - 1] for path in donors for t in range(1, pre)]
    if len(diffs) < 2:
        raise SyntheticControlError("Too few pre-period differences to estimate noise")
    mean = math.fsum(diffs) / len(diffs)
    return math.sqrt(math.fsum((d - mean) ** 2 for d in diffs) / (len(diffs) - 1))


def fit(
    treated: Sequence[float],
    donors: Mapping[str, Sequence[float]],
    pre_periods: int,
    post_periods: Sequence[int] | None = None,
) -> SyntheticDiDFit:
    """Fit synthetic difference-in-differences.

    `treated` and each donor path cover the same window; the first `pre_periods`
    entries are untreated. `post_periods` lists the indices averaged into tau
    (default: every period after the pre-period). Gaps are returned for every
    period of the window.
    """
    periods = _check(treated, donors, pre_periods)
    post = tuple(post_periods) if post_periods is not None else tuple(range(pre_periods, periods))
    if not post or any(t < pre_periods or t >= periods for t in post):
        raise SyntheticControlError("Post periods must lie after the pre-period")
    names = list(donors)
    paths = [list(donors[name]) for name in names]
    count = len(names)
    sigma = noise_level(paths, pre_periods)
    zeta = (1 * len(post)) ** 0.25 * sigma

    def pre_mean(path: Sequence[float]) -> float:
        return math.fsum(path[:pre_periods]) / pre_periods

    def post_mean(path: Sequence[float]) -> float:
        return math.fsum(path[t] for t in post) / len(post)

    # Unit weights: centre over pre periods to absorb the intercept.
    target = [treated[t] - pre_mean(treated) for t in range(pre_periods)]
    columns = [[path[t] - pre_mean(path) for t in range(pre_periods)] for path in paths]
    if sigma > 0:
        aug_target, aug_columns = _ridge_augment(target, columns, zeta**2 * pre_periods)
    else:
        aug_target, aug_columns = target, columns
    omega, _ = simplex_weights(aug_target, aug_columns)
    intercept = pre_mean(treated) - math.fsum(omega[j] * pre_mean(paths[j]) for j in range(count))
    residuals = [
        treated[t] - intercept - math.fsum(omega[j] * paths[j][t] for j in range(count))
        for t in range(pre_periods)
    ]
    pre_rmse = math.sqrt(math.fsum(r * r for r in residuals) / pre_periods)

    # Time weights: centre across donors to absorb the intercept.
    outcome = [post_mean(path) for path in paths]
    outcome_mean = math.fsum(outcome) / count
    b = [value - outcome_mean for value in outcome]
    time_columns = []
    for t in range(pre_periods):
        column_mean = math.fsum(path[t] for path in paths) / count
        time_columns.append([path[t] - column_mean for path in paths])
    penalty = (1e-6 * sigma) ** 2 * count
    if penalty > 0:
        aug_b, aug_time = _ridge_augment(b, time_columns, penalty)
    else:
        aug_b, aug_time = b, time_columns
    lam, _ = simplex_weights(aug_b, aug_time)

    def baseline(path: Sequence[float]) -> float:
        return math.fsum(lam[t] * path[t] for t in range(pre_periods))

    treated_base = baseline(treated)
    donor_base = [baseline(path) for path in paths]
    gaps = tuple(
        (treated[t] - treated_base)
        - math.fsum(omega[j] * (paths[j][t] - donor_base[j]) for j in range(count))
        for t in range(periods)
    )
    tau = math.fsum(gaps[t] for t in post) / len(post)
    return SyntheticDiDFit(
        unit_weights=dict(zip(names, omega, strict=True)),
        unit_intercept=intercept,
        time_weights=tuple(lam),
        post_periods=post,
        tau=tau,
        gaps=gaps,
        zeta=zeta,
        sigma=sigma,
        pre_rmse=pre_rmse,
    )


def placebo(
    treated_fit: SyntheticDiDFit,
    donors: Mapping[str, Sequence[float]],
    pre_periods: int,
) -> PlaceboSummary:
    """Placebo in space: refit with each donor as the treated unit and the other donors only.

    The standard error is the standard deviation of the placebo estimates (the
    placebo variance estimator of Arkhangelsky et al., 2021, section 5). The rank
    counts units, the treated one included, whose |tau| is at least the treated
    |tau|; the p-value is rank divided by the number of units.
    """
    if len(donors) < 3:
        raise SyntheticControlError("Need at least three donors for placebo inference")
    estimates: dict[str, float] = {}
    for name, path in donors.items():
        others = {other: series for other, series in donors.items() if other != name}
        estimates[name] = fit(path, others, pre_periods, treated_fit.post_periods).tau
    values = list(estimates.values())
    mean = math.fsum(values) / len(values)
    standard_error = math.sqrt(math.fsum((v - mean) ** 2 for v in values) / len(values))
    rank = 1 + sum(1 for v in values if abs(v) >= abs(treated_fit.tau))
    return PlaceboSummary(
        estimates=estimates,
        standard_error=standard_error,
        rank=rank,
        p_value=rank / (len(values) + 1),
    )
