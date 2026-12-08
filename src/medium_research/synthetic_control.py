"""Synthetic control with simplex weights, demeaned variant and placebo-in-space inference.

The methods use only the standard library. Series are plain sequences of floats
indexed by period; the caller decides which periods form the pre-treatment
window. Weights solve

    minimise ||y_pre - X_pre w||^2  subject to  w >= 0, sum(w) = 1

by an exact primal active-set method. A Euclidean projection onto the simplex
is also provided. The demeaned variant subtracts each unit's pre-period mean before
fitting and adds the treated unit's pre-period mean back, so a constant level
difference does not count as misfit (Ferman and Pinto, 2021).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


class SyntheticControlError(ValueError):
    """Invalid inputs for a synthetic control fit."""


@dataclass(frozen=True, slots=True)
class SyntheticControlFit:
    """A fitted synthetic control for one treated unit."""

    weights: dict[str, float]
    synthetic: tuple[float, ...]
    gaps: tuple[float, ...]
    pre_rmspe: float
    post_rmspe: float
    mean_post_gap: float
    iterations: int
    demeaned: bool


@dataclass(frozen=True, slots=True)
class PlaceboResult:
    """Treated fit, placebo fits for each donor and the permutation p-value."""

    treated: SyntheticControlFit
    placebos: dict[str, SyntheticControlFit]
    rmspe_ratio_rank: int
    p_value: float


def project_to_simplex(values: Sequence[float]) -> list[float]:
    """Return the Euclidean projection of a vector onto the probability simplex."""
    if not values:
        raise SyntheticControlError("Cannot project an empty vector")
    ordered = sorted((float(v) for v in values), reverse=True)
    cumulative = 0.0
    threshold = 0.0
    for index, value in enumerate(ordered, start=1):
        cumulative += value
        candidate = (cumulative - 1.0) / index
        if value - candidate > 0:
            threshold = candidate
    return [max(float(v) - threshold, 0.0) for v in values]


def _check_finite(values: Sequence[float], name: str) -> None:
    for value in values:
        if isinstance(value, bool) or not math.isfinite(float(value)):
            raise SyntheticControlError(f"{name} must contain finite numbers")


def _solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Solve a small dense linear system by Gaussian elimination with partial pivoting."""
    size = len(rhs)
    augmented = [[*row, value] for row, value in zip(matrix, rhs, strict=True)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda r: abs(augmented[r][column]))
        if abs(augmented[pivot][column]) < 1e-300:
            raise SyntheticControlError("Singular system in simplex solver")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        for row in range(column + 1, size):
            factor = augmented[row][column] / augmented[column][column]
            if factor != 0.0:
                for k in range(column, size + 1):
                    augmented[row][k] -= factor * augmented[column][k]
    solution = [0.0] * size
    for row in range(size - 1, -1, -1):
        total = augmented[row][size] - math.fsum(
            augmented[row][k] * solution[k] for k in range(row + 1, size)
        )
        solution[row] = total / augmented[row][row]
    return solution


def simplex_weights(
    target: Sequence[float],
    donors: Sequence[Sequence[float]],
    *,
    max_iterations: int = 10_000,
    tolerance: float = 1e-12,
) -> tuple[list[float], int]:
    """Weights on the simplex minimising the squared distance to the target path.

    `donors[j][t]` is donor j in period t. Uses a primal active-set method on the
    quadratic programme min 0.5 w'Gw - c'w subject to sum(w) = 1 and w >= 0,
    with G = X'X and c = X'y. A ridge of 1e-10 times the mean diagonal of G keeps
    the equality-constrained subproblems well posed when donors are collinear.
    Returns the weights and the number of active-set iterations.
    """
    periods = len(target)
    if periods == 0 or not donors:
        raise SyntheticControlError("Need at least one period and one donor")
    if any(len(path) != periods for path in donors):
        raise SyntheticControlError("Every donor path must match the target length")
    _check_finite(target, "target")
    for path in donors:
        _check_finite(path, "donor path")
    count = len(donors)
    gram = [
        [math.fsum(donors[i][t] * donors[j][t] for t in range(periods)) for j in range(count)]
        for i in range(count)
    ]
    ridge = 1e-10 * max(math.fsum(gram[i][i] for i in range(count)) / count, 1e-300)
    for i in range(count):
        gram[i][i] += ridge
    linear = [math.fsum(donors[i][t] * target[t] for t in range(periods)) for i in range(count)]

    def objective(weights: Sequence[float]) -> float:
        quadratic = math.fsum(
            weights[i] * gram[i][j] * weights[j] for i in range(count) for j in range(count)
        )
        return 0.5 * quadratic - math.fsum(linear[i] * weights[i] for i in range(count))

    start = min(range(count), key=lambda j: 0.5 * gram[j][j] - linear[j])
    weights = [0.0] * count
    weights[start] = 1.0
    passive = [start]
    scale = max(abs(value) for row in gram for value in row) or 1.0
    for iteration in range(1, max_iterations + 1):
        size = len(passive)
        system = [[*(gram[i][j] for j in passive), 1.0] for i in passive]
        system.append([*([1.0] * size), 0.0])
        solution = _solve(system, [linear[i] for i in passive] + [1.0])
        candidate = solution[:size]
        if min(candidate) > 0.0:
            for k, j in enumerate(passive):
                weights[j] = candidate[k]
            gradient = [
                math.fsum(gram[i][j] * weights[j] for j in range(count)) - linear[i]
                for i in range(count)
            ]
            level = math.fsum(gradient[j] for j in passive) / size
            outside = [j for j in range(count) if j not in passive]
            if not outside:
                return weights, iteration
            entering = min(outside, key=lambda j: gradient[j])
            if gradient[entering] >= level - tolerance * scale:
                return weights, iteration
            passive.append(entering)
            continue
        step = 1.0
        for k, j in enumerate(passive):
            if candidate[k] <= 0.0 and weights[j] - candidate[k] > 0.0:
                step = min(step, weights[j] / (weights[j] - candidate[k]))
        for k, j in enumerate(passive):
            weights[j] = weights[j] + step * (candidate[k] - weights[j])
        leaving = [j for j in passive if weights[j] <= 1e-15]
        if not leaving:
            leaving = [min(passive, key=lambda j: weights[j])]
        for j in leaving:
            weights[j] = 0.0
        passive = [j for j in passive if j not in leaving]
        if not passive:
            raise SyntheticControlError("Active-set solver lost every donor")
        total = math.fsum(weights[j] for j in passive)
        for j in passive:
            weights[j] /= total
    raise SyntheticControlError(f"Simplex solver did not converge, objective {objective(weights)}")


def fit(
    treated: Sequence[float],
    donors: Mapping[str, Sequence[float]],
    pre_periods: int,
    *,
    demean: bool = False,
) -> SyntheticControlFit:
    """Fit a synthetic control on the first `pre_periods` observations.

    All series must have the same length; periods after `pre_periods` are the
    post-treatment window. With `demean`, each unit's pre-period mean is removed
    before fitting and the treated unit's pre-period mean is restored afterwards.
    """
    length = len(treated)
    if not 2 <= pre_periods < length:
        raise SyntheticControlError("Need at least two pre-periods and one post-period")
    if not donors:
        raise SyntheticControlError("Need at least one donor")
    names = sorted(donors)
    paths = [list(map(float, donors[name])) for name in names]
    if any(len(path) != length for path in paths):
        raise SyntheticControlError("Every donor path must match the treated length")
    target = list(map(float, treated))
    _check_finite(target, "treated path")
    for path in paths:
        _check_finite(path, "donor path")

    def pre_mean(series: Sequence[float]) -> float:
        return math.fsum(series[:pre_periods]) / pre_periods

    if demean:
        target_offset = pre_mean(target)
        fit_target = [value - target_offset for value in target]
        fit_paths = [[value - pre_mean(path) for value in path] for path in paths]
    else:
        target_offset = 0.0
        fit_target = target
        fit_paths = paths
    weights, iterations = simplex_weights(
        fit_target[:pre_periods], [path[:pre_periods] for path in fit_paths]
    )
    synthetic = [
        target_offset + math.fsum(w * path[t] for w, path in zip(weights, fit_paths, strict=True))
        for t in range(length)
    ]
    gaps = [target[t] - synthetic[t] for t in range(length)]
    pre = gaps[:pre_periods]
    post = gaps[pre_periods:]
    return SyntheticControlFit(
        weights={name: w for name, w in zip(names, weights, strict=True)},
        synthetic=tuple(synthetic),
        gaps=tuple(gaps),
        pre_rmspe=math.sqrt(math.fsum(g * g for g in pre) / len(pre)),
        post_rmspe=math.sqrt(math.fsum(g * g for g in post) / len(post)),
        mean_post_gap=math.fsum(post) / len(post),
        iterations=iterations,
        demeaned=demean,
    )


def placebo_test(
    treated_name: str,
    series: Mapping[str, Sequence[float]],
    pre_periods: int,
    *,
    demean: bool = False,
) -> PlaceboResult:
    """Fit the treated unit and every donor as a placebo; rank the RMSPE ratio.

    `series` holds the treated unit and all donors. Each placebo uses the other
    donors only, never the treated unit. The p-value is the rank of the treated
    unit's post/pre RMSPE ratio among all units, divided by the number of units.
    """
    if treated_name not in series:
        raise SyntheticControlError("Treated unit missing from series")
    donors = {name: path for name, path in series.items() if name != treated_name}
    if len(donors) < 2:
        raise SyntheticControlError("Need at least two donors for placebo inference")
    treated_fit = fit(series[treated_name], donors, pre_periods, demean=demean)
    placebos = {
        name: fit(
            donors[name],
            {other: path for other, path in donors.items() if other != name},
            pre_periods,
            demean=demean,
        )
        for name in sorted(donors)
    }

    def ratio(result: SyntheticControlFit) -> float:
        if result.pre_rmspe == 0.0:
            return math.inf
        return result.post_rmspe / result.pre_rmspe

    treated_ratio = ratio(treated_fit)
    rank = 1 + sum(1 for result in placebos.values() if ratio(result) > treated_ratio)
    return PlaceboResult(
        treated=treated_fit,
        placebos=placebos,
        rmspe_ratio_rank=rank,
        p_value=rank / (len(placebos) + 1),
    )
