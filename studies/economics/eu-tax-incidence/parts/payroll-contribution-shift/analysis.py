"""Part 1: who bore Romania's 2018 and Lithuania's 2019 shift of social contributions.

The analysis reads either the canonical Eurostat snapshot, verifying each file's
SHA-256 against the configuration (--registry-root), or the curated platform
tables resolved offline from the part's article-data contract (--inputs). It
builds log labour cost indices rebased to the last pre-reform year, and
estimates the pass-back share theta = 1 - g / m with a synthetic control, where
g is the mean post-reform gap in log total labour cost and m the change that
would occur if gross pay had not moved at all. The
research design is recorded in the study README before data acquisition.
"""

import argparse
import csv
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from statistics import median
from typing import Any, cast

from medium_research.synthetic_control import PlaceboResult, SyntheticControlFit, placebo_test

COMPONENT_ORDER = ("total", "wages", "other")


# ---------------------------------------------------------------------------
# Inputs


def read_jsonstat(path: Path) -> list[dict[str, Any]]:
    """Return JSON-stat 2.0 observations as rows keyed by dimension identifier."""
    document = json.loads(path.read_bytes())
    ids: list[str] = document["id"]
    sizes: list[int] = document["size"]
    categories: list[list[str]] = []
    for key in ids:
        index = document["dimension"][key]["category"]["index"]
        categories.append(list(index) if isinstance(index, list) else sorted(index, key=index.get))
    strides = [1] * len(sizes)
    for position in range(len(sizes) - 2, -1, -1):
        strides[position] = strides[position + 1] * sizes[position + 1]
    status = document.get("status", {})
    rows: list[dict[str, Any]] = []
    for key, value in document["value"].items():
        offset = int(key)
        row: dict[str, Any] = {
            dim: cats[(offset // stride) % len(cats)]
            for dim, stride, cats in zip(ids, strides, categories, strict=True)
        }
        row["value"] = value
        row["flag"] = status.get(key, "") if isinstance(status, dict) else ""
        rows.append(row)
    return rows


# The contract names of the platform inputs and the registry files they were curated from.
INPUT_FILES = {
    "labour_cost_index": "lc_lci_r2_q.json",
    "labour_cost_levels": "lc_lci_lev.json",
    "minimum_wages": "earn_mw_cur.json",
}


def read_parquet_rows(path: Path, columns: Sequence[str]) -> list[dict[str, Any]]:
    """Return curated Silver rows in the shape read_jsonstat returns.

    The curated tables keep every JSON-stat dimension, the value and the status. As in
    read_jsonstat, only cells with a value are returned, years become strings and a
    missing status becomes an empty flag.
    """
    parquet = import_module("pyarrow.parquet")
    table = parquet.read_table(path, columns=list(columns))
    rows: list[dict[str, Any]] = []
    for record in table.to_pylist():
        if record.get("value") is None:
            continue
        status = record.pop("status", None)
        record["time"] = str(record["time"])
        record["flag"] = "" if status is None else str(status)
        rows.append(record)
    return rows


def platform_rows(report_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Read the verified Parquet files named in the runner's offline SDK report."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    if set(datasets) != set(INPUT_FILES):
        raise ValueError(f"Expected platform inputs {sorted(INPUT_FILES)}, got {sorted(datasets)}")
    return {
        name: read_parquet_rows(
            Path(str(entry["path"])), cast(Sequence[str], entry["selected_columns"])
        )
        for name, entry in datasets.items()
    }


def registry_rows(
    registry_root: Path, config: Mapping[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Read the pinned registry files, after their SHA-256 check."""
    paths = verified_inputs(registry_root, config)
    return {name: read_jsonstat(paths[file]) for name, file in INPUT_FILES.items()}


def verified_inputs(registry_root: Path, config: Mapping[str, Any]) -> dict[str, Path]:
    """Locate the registry files and refuse any whose SHA-256 differs from the pin."""
    folder = registry_root / "datasets" / str(config["registry_dataset"]) / "raw"
    paths: dict[str, Path] = {}
    for name, expected in cast(Mapping[str, str], config["registry_files"]).items():
        path = folder / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            raise ValueError(f"{name}: SHA-256 {digest} differs from pinned {expected}")
        paths[name] = path
    return paths


def quarter_range(first: str, last: str) -> list[str]:
    """Inclusive list of quarters written as YYYY-Qn."""
    year, quarter = int(first[:4]), int(first[-1])
    end = (int(last[:4]), int(last[-1]))
    result: list[str] = []
    while (year, quarter) <= end:
        result.append(f"{year}-Q{quarter}")
        quarter += 1
        if quarter == 5:
            year, quarter = year + 1, 1
    return result


@dataclass(frozen=True, slots=True)
class Panel:
    """Labour cost index values and flags by (geo, activity, component, quarter)."""

    values: dict[tuple[str, str, str, str], float]
    flags: dict[tuple[str, str, str, str], str]

    def series(
        self, geo: str, activity: str, component: str, periods: Sequence[str]
    ) -> list[float] | None:
        result: list[float] = []
        for period in periods:
            value = self.values.get((geo, activity, component, period))
            if value is None or value <= 0:
                return None
            result.append(float(value))
        return result


def load_panel(path: Path) -> Panel:
    return panel_from_rows(read_jsonstat(path))


def panel_from_rows(rows: Sequence[Mapping[str, Any]]) -> Panel:
    values: dict[tuple[str, str, str, str], float] = {}
    flags: dict[tuple[str, str, str, str], str] = {}
    for row in rows:
        if row["value"] is None:
            continue
        key = (row["geo"], row["nace_r2"], row["lcstruct"], row["time"])
        values[key] = float(row["value"])
        if row["flag"]:
            flags[key] = str(row["flag"])
    return Panel(values, flags)


# ---------------------------------------------------------------------------
# Transformations and statutory arithmetic


def log_rebased(values: Sequence[float], reference: slice) -> list[float]:
    logs = [math.log(v) for v in values]
    window = logs[reference]
    base = math.fsum(window) / len(window)
    return [value - base for value in logs]


def detrend(values: Sequence[float], pre_periods: int) -> list[float]:
    """Remove the ordinary least squares linear trend fitted on the pre-period."""
    xs = list(range(pre_periods))
    ys = values[:pre_periods]
    x_mean = math.fsum(xs) / pre_periods
    y_mean = math.fsum(ys) / pre_periods
    slope = math.fsum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True)) / math.fsum(
        (x - x_mean) ** 2 for x in xs
    )
    intercept = y_mean - slope * x_mean
    return [value - (intercept + slope * t) for t, value in enumerate(values)]


def mechanical_effect(rates: Mapping[str, Any]) -> float:
    """Change in log labour cost if gross pay did not move (employers keep the cut)."""
    return math.log(
        (1 + float(rates["employer_rate_after"])) / (1 + float(rates["employer_rate_before"]))
    )


def net_share(rates: Mapping[str, Any], when: str) -> float:
    """Net pay per unit of gross pay, ignoring personal allowances and ceilings."""
    employee = float(rates[f"employee_rate_{when}"])
    income_tax = float(rates[f"income_tax_{when}"])
    if rates["income_tax_base"] == "after_contributions":
        return (1 - employee) * (1 - income_tax)
    if rates["income_tax_base"] == "gross":
        return 1 - employee - income_tax
    raise ValueError("income_tax_base must be after_contributions or gross")


def net_pay_change(theta: float, rates: Mapping[str, Any]) -> float:
    """Implied change in log net pay given a pass-back share theta."""
    m = mechanical_effect(rates)
    return theta * (-m) + math.log(net_share(rates, "after") / net_share(rates, "before"))


# ---------------------------------------------------------------------------
# Estimation


@dataclass(frozen=True, slots=True)
class Specification:
    """How the outcome is transformed before fitting."""

    name: str
    detrended: bool
    demeaned: bool


PLAIN = Specification("synthetic control on rebased log index", detrended=False, demeaned=False)
FALLBACK = Specification(
    "demeaned synthetic control on detrended log index", detrended=True, demeaned=True
)


def prepared(
    panel: Panel,
    geos: Sequence[str],
    activity: str,
    component: str,
    periods: Sequence[str],
    pre_periods: int,
    reference_quarters: int,
    spec: Specification,
) -> dict[str, list[float]]:
    reference = slice(pre_periods - reference_quarters, pre_periods)
    result: dict[str, list[float]] = {}
    for geo in geos:
        raw = panel.series(geo, activity, component, periods)
        if raw is None:
            continue
        series = log_rebased(raw, reference)
        if spec.detrended:
            series = detrend(series, pre_periods)
        result[geo] = series
    return result


def run_placebo(
    treated: str, series: Mapping[str, Sequence[float]], pre_periods: int, spec: Specification
) -> PlaceboResult:
    return placebo_test(treated, series, pre_periods, demean=spec.demeaned)


def theta_from_gap(gap: float, m: float) -> float:
    return 1 - gap / m


def quantile(values: Sequence[float], probability: float) -> float:
    """Linear-interpolation quantile (type 7)."""
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def summarise_total(result: PlaceboResult, m: float) -> dict[str, Any]:
    treated = result.treated
    g = treated.mean_post_gap
    placebo_gaps = {name: fit_.mean_post_gap for name, fit_ in result.placebos.items()}
    placebo_thetas = [theta_from_gap(gap, m) for gap in placebo_gaps.values()]
    pre = treated.pre_rmspe

    def scaled(value: float, fit_: SyntheticControlFit) -> float:
        return abs(value) / fit_.pre_rmspe if fit_.pre_rmspe > 0 else math.inf

    neutral_stat = scaled(g, treated)
    retention_stat = scaled(g - m, treated)
    placebo_stats = [scaled(fit_.mean_post_gap, fit_) for fit_ in result.placebos.values()]
    count = len(placebo_stats) + 1
    return {
        "mean_post_gap": g,
        "theta": theta_from_gap(g, m),
        "pre_rmspe": pre,
        "post_rmspe": treated.post_rmspe,
        "rmspe_ratio_rank": result.rmspe_ratio_rank,
        "p_value_rmspe_ratio": result.p_value,
        "p_value_neutral_mean_gap": (1 + sum(s >= neutral_stat for s in placebo_stats)) / count,
        "p_value_full_retention": (1 + sum(s >= retention_stat for s in placebo_stats)) / count,
        "placebo_theta_p05": quantile(placebo_thetas, 0.05),
        "placebo_theta_p95": quantile(placebo_thetas, 0.95),
        "placebo_theta_min": min(placebo_thetas),
        "placebo_theta_max": max(placebo_thetas),
        "placebo_pre_rmspe_median": median(fit_.pre_rmspe for fit_ in result.placebos.values()),
        "weights": {k: v for k, v in sorted(treated.weights.items()) if v > 1e-6},
        "donors": sorted(result.placebos),
    }


@dataclass(frozen=True, slots=True)
class CaseResult:
    country: str
    periods: list[str]
    pre_periods: int
    spec: Specification
    m: float
    by_component: dict[str, PlaceboResult]
    summary: dict[str, Any]


def estimate_case(
    panel: Panel,
    country: str,
    donors: Sequence[str],
    config: Mapping[str, Any],
    *,
    activity: str | None = None,
    drop_quarter_before: bool = False,
    spec: Specification | None = None,
) -> CaseResult:
    """Fit one treated country on all three components with placebo inference."""
    rates = config["treated"][country]
    activity = activity or str(config["activity"])
    all_periods = quarter_range(str(config["first_quarter"]), str(config["last_quarter"]))
    reform = all_periods.index(str(rates["reform_quarter"]))
    periods = list(all_periods)
    if drop_quarter_before:
        periods.pop(reform - 1)
        reform -= 1
    pre_periods = reform
    reference = int(config["reference_quarters"])
    geos = [country, *donors]
    m = mechanical_effect(rates)

    def fit_all(chosen: Specification) -> dict[str, PlaceboResult]:
        out: dict[str, PlaceboResult] = {}
        for name in COMPONENT_ORDER:
            component = str(config["components"][name])
            series = prepared(
                panel, geos, activity, component, periods, pre_periods, reference, chosen
            )
            if country not in series:
                continue
            out[name] = run_placebo(country, series, pre_periods, chosen)
        return out

    if spec is None:
        results = fit_all(PLAIN)
        total = results["total"]
        threshold = float(config["fallback_rmspe_multiple"]) * median(
            fit_.pre_rmspe for fit_ in total.placebos.values()
        )
        chosen = PLAIN
        if total.treated.pre_rmspe > threshold:
            chosen = FALLBACK
            results = fit_all(FALLBACK)
        rule = {
            "treated_pre_rmspe_plain": total.treated.pre_rmspe,
            "threshold": threshold,
            "fallback_used": chosen is FALLBACK,
        }
    else:
        chosen = spec
        results = fit_all(spec)
        rule = {"fixed_specification": True}

    summary = summarise_total(results["total"], m)
    summary["specification"] = chosen.name
    summary["selection_rule"] = rule
    summary["mechanical_effect_m"] = m
    if "wages" in results:
        g_w = results["wages"].treated.mean_post_gap
        summary["wage_gap"] = g_w
        summary["theta_wages"] = g_w / (-m)
        summary["wage_p_value_rmspe_ratio"] = results["wages"].p_value
        wage_placebos = [fit_.mean_post_gap / (-m) for fit_ in results["wages"].placebos.values()]
        summary["placebo_theta_wages_p05"] = 1 + quantile(wage_placebos, 0.05)
        summary["placebo_theta_wages_p95"] = 1 + quantile(wage_placebos, 0.95)
    if "other" in results:
        summary["other_gap"] = results["other"].treated.mean_post_gap
        summary["other_p_value_rmspe_ratio"] = results["other"].p_value
    summary["net_pay_change_at_theta"] = net_pay_change(summary["theta"], rates)
    summary["net_pay_change_full_pass_back"] = net_pay_change(1.0, rates)
    summary["net_pay_change_full_retention"] = net_pay_change(0.0, rates)
    summary["gaps_by_quarter"] = {
        periods[pre_periods + k]: gap
        for k, gap in enumerate(results["total"].treated.gaps[pre_periods:])
    }
    summary["periods"] = [periods[0], periods[pre_periods - 1], periods[pre_periods], periods[-1]]
    return CaseResult(country, periods, pre_periods, chosen, m, results, summary)


# ---------------------------------------------------------------------------
# Donor screen and descriptive checks


def complete_geos(panel: Panel, activity: str, config: Mapping[str, Any]) -> list[str]:
    periods = quarter_range(str(config["first_quarter"]), str(config["last_quarter"]))
    found = sorted({key[0] for key in panel.values})
    keep: list[str] = []
    for geo in found:
        if all(
            panel.series(geo, activity, str(code), periods) is not None
            for code in cast(Mapping[str, str], config["components"]).values()
        ):
            keep.append(geo)
    return keep


def non_wage_ratio_change(
    panel: Panel, geo: str, activity: str, years: Sequence[int], config: Mapping[str, Any]
) -> float | None:
    """Change in ln(other / wages) between annual means of the two screen years."""
    components = cast(Mapping[str, str], config["components"])
    means: list[float] = []
    for year in years:
        periods = [f"{year}-Q{q}" for q in range(1, 5)]
        other = panel.series(geo, activity, components["other"], periods)
        wages = panel.series(geo, activity, components["wages"], periods)
        if other is None or wages is None:
            return None
        means.append(math.fsum(math.log(o / w) for o, w in zip(other, wages, strict=True)) / 4)
    return means[1] - means[0]


def share_to_ratio_threshold(share_percent: float, points: float) -> float:
    s0 = share_percent / 100
    s1 = s0 + points / 100
    return math.log(s1 / (1 - s1)) - math.log(s0 / (1 - s0))


def lcs_shares(rows: Sequence[Mapping[str, Any]], activity: str) -> dict[str, dict[str, float]]:
    shares: dict[str, dict[str, float]] = {}
    for row in rows:
        if (
            row["lcstruct"] == "D2-D4_MD5_RAT"
            and row["nace_r2"] == activity
            and row["unit"] == "EUR"
            and row["value"] is not None
        ):
            shares.setdefault(row["geo"], {})[row["time"]] = float(row["value"])
    return shares


def lcs_levels(
    rows: Sequence[Mapping[str, Any]], activity: str
) -> dict[str, dict[str, dict[str, float]]]:
    """Hourly labour cost levels in national currency by geo, year and component."""
    levels: dict[str, dict[str, dict[str, float]]] = {}
    for row in rows:
        if row["nace_r2"] == activity and row["unit"] == "NAC" and row["value"] is not None:
            levels.setdefault(row["geo"], {}).setdefault(row["time"], {})[row["lcstruct"]] = float(
                row["value"]
            )
    return levels


def minimum_wages(path: Path) -> dict[str, dict[str, float]]:
    return minimum_wages_from_rows(read_jsonstat(path))


def minimum_wages_from_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, float]]:
    wages: dict[str, dict[str, float]] = {}
    for row in rows:
        if row["currency"] == "NAC" and row["value"] is not None:
            wages.setdefault(row["geo"], {})[row["time"]] = float(row["value"])
    return wages


# ---------------------------------------------------------------------------
# Figures


def draw_figures(
    output: Path, cases: Mapping[str, CaseResult], sections: list[dict[str, Any]]
) -> None:
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    colours = {
        "actual": "#1f4e79",
        "synthetic": "#7a7a7a",
        "retention": "#b5402a",
        "placebo": "#c9c9c9",
    }
    names = {"RO": "Romania", "LT": "Lithuania"}

    def x_positions(case: CaseResult) -> list[float]:
        return [int(p[:4]) + (int(p[-1]) - 1) / 4 for p in case.periods]

    paths_meta = FigureMetadata(
        figure_id="labour-cost-paths",
        title="Hourly labour cost after the contribution shift",
        caption=(
            "Log labour cost index of the business economy: the country, its synthetic "
            "control, and the path if employers had kept the whole contribution cut "
            "(synthetic control plus m). Lithuania is rebased to its last four pre-reform "
            "quarters. Romania grew faster than any mix of donors, so, as fixed in the "
            "design, its series are deviations from each country's linear pre-reform trend."
        ),
        alt_text=(
            "Two panels, Romania and Lithuania. In each, the actual labour cost line follows its "
            "synthetic control after the reform instead of dropping to the lower dashed line that "
            "shows full retention of the cut by employers."
        ),
        source="Eurostat lc_lci_r2_q (seasonally and calendar adjusted), own calculations.",
        data_kind="empirical",
    )

    def draw_paths(profile: FigureProfile) -> Any:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes_list = figure.subplots(1, 2, sharey=False)
        for axes, code in zip(axes_list, ("RO", "LT"), strict=True):
            case = cases[code]
            treated = case.by_component["total"].treated
            xs = x_positions(case)
            actual = [treated.synthetic[t] + treated.gaps[t] for t in range(len(xs))]
            axes.plot(
                xs,
                list(treated.synthetic),
                color=colours["synthetic"],
                lw=1.4,
                label="Synthetic control",
            )
            axes.plot(xs, actual, color=colours["actual"], lw=1.8, label=names[code])
            post = range(case.pre_periods - 1, len(xs))
            retention = [
                treated.synthetic[t] + (case.m if t >= case.pre_periods else 0.0) for t in post
            ]
            axes.plot(
                [xs[t] for t in post],
                retention,
                color=colours["retention"],
                lw=1.4,
                ls="--",
                label="If employers kept the cut",
            )
            axes.axvline(xs[case.pre_periods] - 0.125, color="#444444", lw=0.8, ls=":")
            axes.set_title(names[code], fontsize=profile.font_points + 1)
            axes.set_xlabel("Quarter")
            if case.spec.detrended:
                axes.set_ylabel("Log index, deviation from pre-reform trend")
            else:
                axes.set_ylabel("Log index, last pre-reform year = 0")
            axes.grid(alpha=0.25)
        axes_list[0].legend(fontsize=profile.font_points - 1, loc="upper left", frameon=False)
        if profile.show_title:
            figure.suptitle(paths_meta.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, paths_meta, draw_paths, height_ratio=0.5)

    comp_meta = FigureMetadata(
        figure_id="component-gaps",
        title="Where the cut went: wages, other labour costs and the total",
        caption=(
            "Gap between each country and its synthetic control for wages and salaries, "
            "other labour costs and total labour cost, in log points; grey lines are the "
            "same gaps for every donor treated as a placebo on the same date."
        ),
        alt_text=(
            "Six small panels. For both countries the wage gap jumps up and the other-cost "
            "gap drops sharply at the reform, far outside the grey placebo lines. Romania's "
            "total gap stays within the placebo lines; Lithuania's dips about five log "
            "points below zero."
        ),
        source="Eurostat lc_lci_r2_q (seasonally and calendar adjusted), own calculations.",
        data_kind="empirical",
    )
    labels = {
        "wages": "Wages and salaries",
        "other": "Other labour costs",
        "total": "Total labour cost",
    }

    def draw_components(profile: FigureProfile) -> Any:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        grid = figure.subplots(2, 3, sharex="row")
        for row, code in enumerate(("RO", "LT")):
            case = cases[code]
            xs = x_positions(case)
            for col, name in enumerate(("wages", "other", "total")):
                axes = grid[row][col]
                result = case.by_component[name]
                for placebo in result.placebos.values():
                    axes.plot(xs, list(placebo.gaps), color=colours["placebo"], lw=0.7)
                axes.plot(xs, list(result.treated.gaps), color=colours["actual"], lw=1.8)
                axes.axhline(0, color="#444444", lw=0.6)
                axes.axvline(xs[case.pre_periods] - 0.125, color="#444444", lw=0.8, ls=":")
                axes.set_title(f"{names[code]}: {labels[name]}", fontsize=profile.font_points)
                axes.grid(alpha=0.25)
                if col == 0:
                    axes.set_ylabel("Gap, log points")
        if profile.show_title:
            figure.suptitle(comp_meta.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, comp_meta, draw_components, height_ratio=0.62)

    section_meta = FigureMetadata(
        figure_id="romania-sections",
        title="Romania: pass-back share by sector",
        caption=(
            "Pass-back share theta by NACE section of Romania's business economy, "
            "2018-Q1 to 2019-Q4. "
            "Each grey bar is the 5th to 95th percentile spread of the same statistic for placebo "
            "countries, centred on Romania's estimate. 1 means gross pay rose by the full employer "
            "cut, 0 means it did not move."
        ),
        alt_text=(
            "Dot plot of theta for thirteen Romanian sectors with placebo ranges; most sectors sit "
            "near or above one, none near zero."
        ),
        source="Eurostat lc_lci_r2_q (seasonally and calendar adjusted), own calculations.",
        data_kind="empirical",
    )

    def draw_sections(profile: FigureProfile) -> Any:
        figure = figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )
        axes = figure.subplots(1, 1)
        ordered = sorted(sections, key=lambda item: item["theta"])
        ys = list(range(len(ordered)))
        for y, item in zip(ys, ordered, strict=True):
            centre = item["theta"]
            low = centre - (1 - item["placebo_theta_p05"])
            high = centre + (item["placebo_theta_p95"] - 1)
            axes.plot([low, high], [y, y], color=colours["placebo"], lw=4, solid_capstyle="round")
            axes.plot([centre], [y], "o", color=colours["actual"], ms=5)
        axes.set_yticks(ys)
        axes.set_yticklabels(
            [f"{item['section']}  {item['label']}" for item in ordered],
            fontsize=profile.font_points - 1,
        )
        axes.axvline(1, color="#444444", lw=0.8)
        axes.axvline(0, color=colours["retention"], lw=0.8, ls="--")
        axes.set_xlabel("Pass-back share theta (1 = gross pay rose by the whole employer cut)")
        axes.grid(axis="x", alpha=0.25)
        if profile.show_title:
            axes.set_title(section_meta.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, section_meta, draw_sections, height_ratio=0.75)


# ---------------------------------------------------------------------------
# Main


SECTION_LABELS = {
    "B": "Mining and quarrying",
    "C": "Manufacturing",
    "D": "Electricity and gas",
    "E": "Water and waste",
    "F": "Construction",
    "G": "Trade",
    "H": "Transport",
    "I": "Accommodation and food",
    "J": "Information and communication",
    "K": "Finance and insurance",
    "L": "Real estate",
    "M": "Professional services",
    "N": "Administrative services",
}


def write_csv(path: Path, header: Sequence[str], rows: Sequence[Sequence[object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def rounded(value: object) -> object:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v) for v in value]
    return value


def main(argv: Sequence[str] | None = None, *, with_figures: bool = True) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--registry-root", type=Path)
    source.add_argument("--inputs", type=Path, help="Offline SDK report written by the runner")
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    rows = (
        platform_rows(args.inputs)
        if args.inputs is not None
        else registry_rows(args.registry_root, config)
    )
    panel = panel_from_rows(rows["labour_cost_index"])
    activity = str(config["activity"])
    output: Path = args.output_dir
    (output / "results").mkdir(parents=True, exist_ok=True)

    treated_codes = sorted(cast(Mapping[str, Any], config["treated"]))
    complete = complete_geos(panel, activity, config)
    shares = lcs_shares(rows["labour_cost_levels"], activity)
    candidate = [g for g in complete if g not in treated_codes]
    median_share = median(shares[g]["2016"] for g in candidate if "2016" in shares.get(g, {}))
    threshold = share_to_ratio_threshold(median_share, float(config["donor_screen_share_points"]))
    years = [int(y) for y in config["donor_screen_years"]]
    screen_rows: list[list[object]] = []
    donors: list[str] = []
    for geo in sorted({key[0] for key in panel.values}):
        change = non_wage_ratio_change(panel, geo, activity, years, config)
        status = (
            "treated"
            if geo in treated_codes
            else (
                "incomplete"
                if geo not in complete
                else ("excluded" if change is None or abs(change) > threshold else "donor")
            )
        )
        if status == "donor":
            donors.append(geo)
        screen_rows.append([geo, "" if change is None else round(change, 6), status])
    write_csv(
        output / "results" / "donor_screen.csv",
        ["geo", "change_ln_other_over_wages", "status"],
        screen_rows,
    )

    cases = {code: estimate_case(panel, code, donors, config) for code in treated_codes}

    # Romania by section, with the primary specification chosen for the business economy.
    section_rows: list[dict[str, Any]] = []
    ro = cases["RO"]
    for section in cast(Sequence[str], config["sections"]):
        section_donors = [g for g in donors if g in complete_geos(panel, section, config)]
        if "RO" not in complete_geos(panel, section, config) or len(section_donors) < 5:
            continue
        case = estimate_case(panel, "RO", section_donors, config, activity=section, spec=ro.spec)
        item = {
            "section": section,
            "label": SECTION_LABELS[section],
            **{
                k: case.summary[k]
                for k in (
                    "theta",
                    "theta_wages",
                    "pre_rmspe",
                    "p_value_rmspe_ratio",
                    "p_value_full_retention",
                    "placebo_theta_p05",
                    "placebo_theta_p95",
                )
            },
            "donor_count": len(case.summary["donors"]),
        }
        flagged = cast(Mapping[str, Mapping[str, str]], config["flag_after"]).get("RO", {})
        if section in flagged:
            cutoff = case.periods.index(flagged[section])
            gaps = case.by_component["total"].treated.gaps[case.pre_periods : cutoff]
            item["theta_before_flag"] = theta_from_gap(math.fsum(gaps) / len(gaps), case.m)
            item["flag"] = f"sector-specific tax exemptions from {flagged[section]}"
        section_rows.append(item)

    # Robustness.
    robustness: list[list[object]] = []
    for code, case in cases.items():
        robustness.append(
            [code, "primary", case.spec.name, case.summary["theta"], case.summary["pre_rmspe"]]
        )
        other = FALLBACK if case.spec is PLAIN else PLAIN
        alt = estimate_case(panel, code, donors, config, spec=other)
        robustness.append(
            [
                code,
                "other specification",
                other.name,
                alt.summary["theta"],
                alt.summary["pre_rmspe"],
            ]
        )
        early = estimate_case(panel, code, donors, config, drop_quarter_before=True, spec=case.spec)
        robustness.append(
            [
                code,
                "quarter before reform dropped (anticipation)",
                case.spec.name,
                early.summary["theta"],
                early.summary["pre_rmspe"],
            ]
        )
        all_donors = [g for g in complete if g not in treated_codes]
        unscreened = estimate_case(panel, code, all_donors, config, spec=case.spec)
        robustness.append(
            [
                code,
                "no donor screen",
                case.spec.name,
                unscreened.summary["theta"],
                unscreened.summary["pre_rmspe"],
            ]
        )
        for donor, weight in sorted(case.summary["weights"].items()):
            if weight < float(config["loo_weight_threshold"]):
                continue
            loo = estimate_case(
                panel, code, [g for g in donors if g != donor], config, spec=case.spec
            )
            robustness.append(
                [
                    code,
                    f"leave out {donor}",
                    case.spec.name,
                    loo.summary["theta"],
                    loo.summary["pre_rmspe"],
                ]
            )
    write_csv(
        output / "results" / "robustness.csv",
        ["country", "variant", "specification", "theta", "pre_rmspe"],
        [
            [r[0], r[1], r[2], round(cast(float, r[3]), 6), round(cast(float, r[4]), 6)]
            for r in robustness
        ],
    )

    # Gaps for every unit and component.
    gap_rows: list[list[object]] = []
    for code, case in cases.items():
        for name, result in case.by_component.items():
            units: list[tuple[str, SyntheticControlFit]] = [
                (code, result.treated),
                *result.placebos.items(),
            ]
            for unit, fit_ in units:
                role = "treated" if unit == code else "placebo"
                for t, period in enumerate(case.periods):
                    gap_rows.append(
                        [
                            code,
                            name,
                            unit,
                            role,
                            period,
                            round(fit_.synthetic[t] + fit_.gaps[t], 6),
                            round(fit_.synthetic[t], 6),
                            round(fit_.gaps[t], 6),
                        ]
                    )
    write_csv(
        output / "results" / "gaps.csv",
        ["case", "component", "unit", "role", "quarter", "actual", "synthetic", "gap"],
        gap_rows,
    )
    section_header: list[str] = []
    for item in section_rows:
        section_header.extend(k for k in item if k not in section_header)
    write_csv(
        output / "results" / "sections.csv",
        section_header,
        [[rounded(item.get(k, "")) for k in section_header] for item in section_rows],
    )

    # Descriptive checks: observed non-wage share and minimum wages.
    wages_min = minimum_wages_from_rows(rows["minimum_wages"])
    descriptive: dict[str, Any] = {}
    for code in treated_codes:
        rates = config["treated"][code]
        before, after = str(rates["minimum_wage_before"]), str(rates["minimum_wage_after"])
        mw_b, mw_a = wages_min[code][before], wages_min[code][after]
        er_b, er_a = float(rates["employer_rate_before"]), float(rates["employer_rate_after"])
        descriptive[code] = {
            "non_wage_share_lcs": shares.get(code, {}),
            "statutory_employer_share_before": er_b / (1 + er_b),
            "statutory_employer_share_after": er_a / (1 + er_a),
            "minimum_wage_before": {before: mw_b},
            "minimum_wage_after": {after: mw_a},
            "minimum_wage_gross_change": mw_a / mw_b - 1,
            "minimum_wage_full_conversion": mw_b * (1 + er_b) / (1 + er_a),
            "minimum_wage_employer_cost_change": mw_a * (1 + er_a) / (mw_b * (1 + er_b)) - 1,
            "break_flags": sorted(
                {
                    f"{k[2]} {k[3]} {v}"
                    for k, v in panel.flags.items()
                    if k[0] == code and k[1] == activity and v == "b"
                }
            ),
        }

    # Composition check: other labour costs per unit of wages, from the 2016 survey levels
    # carried forward with the annual mean of each component index, against the statutory
    # employer rate. The difference is other labour cost that is not an employer contribution.
    levels = lcs_levels(rows["labour_cost_levels"], activity)
    components = cast(Mapping[str, str], config["components"])
    for code in treated_codes:
        rates = config["treated"][code]
        reform_year = int(str(rates["reform_quarter"])[:4])
        base = levels[code]["2016"]
        ratios: dict[str, float] = {}
        for year in (reform_year - 1, reform_year):
            quarters = [f"{year}-Q{q}" for q in range(1, 5)]
            base_quarters = [f"2016-Q{q}" for q in range(1, 5)]
            scaled = {}
            for name in ("wages", "other"):
                now = panel.series(code, activity, components[name], quarters)
                then = panel.series(code, activity, components[name], base_quarters)
                assert now is not None and then is not None
                scaled[name] = base[components[name]] * math.fsum(now) / math.fsum(then)
            ratios[str(year)] = scaled["other"] / scaled["wages"]
        before, after = ratios[str(reform_year - 1)], ratios[str(reform_year)]
        descriptive[code]["other_over_wages"] = ratios
        growth: dict[str, dict[str, float]] = {}
        for name in ("total", "wages"):
            growth[name] = {}
            for year in range(reform_year - 3, reform_year + 2):
                now = panel.series(
                    code, activity, components[name], [f"{year}-Q{q}" for q in range(1, 5)]
                )
                then = panel.series(
                    code, activity, components[name], [f"{year - 1}-Q{q}" for q in range(1, 5)]
                )
                assert now is not None and then is not None
                growth[name][str(year)] = math.fsum(now) / math.fsum(then) - 1
        descriptive[code]["annual_growth"] = growth
        descriptive[code]["non_contribution_other_costs_before"] = before - float(
            rates["employer_rate_before"]
        )
        descriptive[code]["non_contribution_other_costs_after"] = after - float(
            rates["employer_rate_after"]
        )

    estimates = {
        "study_id": "eu-tax-incidence",
        "analysis_id": "payroll-contribution-shift",
        **(
            {"platform_inputs": sorted(INPUT_FILES)}
            if args.inputs is not None
            else {
                "registry_dataset": config["registry_dataset"],
                "registry_files": config["registry_files"],
            }
        ),
        "donor_screen": {
            "median_2016_non_wage_share": median_share,
            "ln_ratio_threshold": threshold,
            "donors": donors,
        },
        "cases": {code: case.summary for code, case in cases.items()},
        "descriptive": descriptive,
    }
    (output / "results" / "estimates.json").write_text(
        json.dumps(rounded(estimates), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if with_figures:
        draw_figures(output, cases, section_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
