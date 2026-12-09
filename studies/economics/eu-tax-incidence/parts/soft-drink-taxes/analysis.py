"""Part 4: how much of Poland's 2021 fee on sweetened drinks reached consumer prices.

The analysis reuses the inputs of Part 2 (monthly HICP and HICP at constant tax
rates, ECOICOP version 1, EU-27, 2002 to 2025), from the canonical Eurostat
snapshot after each file's SHA-256 check or from the curated platform tables of
its article-data contract, and runs the design recorded in the study README before any
cross-country price comparison: a synthetic control on the soft-drink class
CP0122 for Poland (and Spain, which raised VAT on sweetened drinks in the same
month), synthetic difference-in-differences and within-country checks, and an
EU panel of every soft-drink tax event with the Part 2 event estimator, whose
functions are imported rather than copied.
"""

import argparse
import csv
import importlib.util
import json
import math
from collections.abc import Mapping, Sequence
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, cast

from medium_research.synthetic_control import SyntheticControlFit, placebo_test
from medium_research.synthetic_did import fit as sdid_fit
from medium_research.synthetic_did import placebo as sdid_placebo

PART2_PATH = Path(__file__).resolve().parent.parent / "vat-pass-through" / "analysis.py"


def part2() -> ModuleType:
    """The Part 2 analysis module (data loading and the stacked event estimator)."""
    spec = importlib.util.spec_from_file_location("eu_tax_incidence_part2", PART2_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {PART2_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


Key = tuple[str, str]


# ---------------------------------------------------------------------------
# Outcome, benchmark and donors


def seasonal_outcome(
    logs: Sequence[float | None], months: Sequence[str], pre: Sequence[int]
) -> list[float | None]:
    """Log index minus its pre-period mean for the same calendar month."""
    means: dict[str, float] = {}
    for calendar in {months[t][5:] for t in pre}:
        values = [logs[t] for t in pre if months[t][5:] == calendar]
        if any(v is None for v in values):
            raise ValueError("Incomplete pre-period")
        means[calendar] = math.fsum(cast(list[float], values)) / len(values)
    return [None if v is None else v - means[m[5:]] for v, m in zip(logs, months, strict=True)]


def cumulative_shock(shock: Sequence[float | None], post: Sequence[int]) -> list[float]:
    """Cumulative mechanical shock from the first post month, by post month."""
    total = 0.0
    path = []
    for t in post:
        total += shock[t] or 0.0
        path.append(total)
    return path


def quiet(shock: Sequence[float | None], window: Sequence[int], limit: float) -> bool:
    return all(shock[t] is not None and abs(cast(float, shock[t])) < limit for t in window)


def donor_pool(
    price: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    cls: str,
    excluded: set[str],
    window: Sequence[int],
    limit: float,
) -> tuple[list[str], dict[str, str]]:
    """Same-class units with complete data and no tax shock of `limit` or more in the window."""
    keep: list[str] = []
    reasons: dict[str, str] = {}
    for geo in sorted({g for g, c in price if c == cls}):
        if geo in excluded:
            continue
        series = price[(geo, cls)]
        if any(series[t] is None for t in window):
            reasons[geo] = "incomplete"
        elif not quiet(shock[(geo, cls)], window, limit):
            reasons[geo] = "tax shock in window"
        else:
            keep.append(geo)
    return keep, reasons


# ---------------------------------------------------------------------------
# Case estimates


def mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def within_country(
    outcome: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    geo: str,
    donors: Sequence[str],
    cls: str,
    food: Sequence[str],
    window: Sequence[int],
    pre: Sequence[int],
    post: Sequence[int],
    limit: float,
) -> dict[str, Any]:
    """CP0122 minus the country's untaxed food classes, against the same difference in donors."""

    def difference(country: str) -> tuple[float, int] | None:
        classes = [
            k
            for k in food
            if (country, k) in outcome
            and all(outcome[(country, k)][t] is not None for t in window)
            and quiet(shock[(country, k)], window, limit)
        ]
        if not classes:
            return None
        series = outcome[(country, cls)]
        path = {
            t: cast(float, series[t])
            - mean([cast(float, outcome[(country, k)][t]) for k in classes])
            for t in window
        }
        return mean([path[t] for t in post]) - mean([path[t] for t in pre]), len(classes)

    own = difference(geo)
    others = {d: difference(d) for d in donors}
    usable = {d: v for d, v in others.items() if v is not None}
    if own is None or not usable:
        return {"status": "not estimable"}
    return {
        "status": "estimated",
        "treated_change": own[0],
        "treated_food_classes": own[1],
        "donor_mean_change": mean([v[0] for v in usable.values()]),
        "donors": len(usable),
        "gap": own[0] - mean([v[0] for v in usable.values()]),
    }


def run_case(
    case: Mapping[str, Any],
    price: Mapping[Key, Sequence[float | None]],
    outcome: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    months: Sequence[str],
    config: Mapping[str, Any],
    treated_geos: set[str],
) -> dict[str, Any]:
    """Synthetic control, placebo inference, SDID and the within-country check for one case."""
    cls = str(config["outcome_class"])
    geo = str(case["geo"])
    pre_first, pre_last = (months.index(m) for m in config["pre_period"])
    post_first, post_last = (months.index(m) for m in config["post_period"])
    pre = list(range(pre_first, pre_last + 1))
    post = list(range(post_first, post_last + 1))
    window = pre + post
    limit = float(config["donor_screen"])
    donors, reasons = donor_pool(price, shock, cls, treated_geos, window, limit)
    path = cumulative_shock(shock[(geo, cls)], post)
    benchmark = mean(path)
    pre_shock = [shock[(geo, cls)][t] for t in pre]
    record: dict[str, Any] = {
        "geo": geo,
        "label": case["label"],
        "instrument": case["instrument"],
        "donors": donors,
        "excluded": reasons,
        "cumulative_shock": path,
        "benchmark": benchmark,
        "max_abs_pre_shock": max(abs(v or 0.0) for v in pre_shock),
    }
    if len(donors) < int(config["minimum_donors"]):
        record["status"] = "too few donors"
        return record
    series = {g: [cast(float, outcome[(g, cls)][t]) for t in window] for g in [geo, *donors]}
    test = placebo_test(geo, series, len(pre))
    treated: SyntheticControlFit = test.treated
    gaps = treated.gaps[len(pre) :]
    half_first, half_last = (months.index(m) for m in config["second_half"])
    half = [k for k, t in enumerate(post) if half_first <= t <= half_last]
    placebo_theta = {g: result.mean_post_gap / benchmark for g, result in test.placebos.items()}
    values = list(placebo_theta.values())
    centre = mean(values)
    donor_paths = {g: series[g] for g in donors}
    sdid = sdid_fit(series[geo], donor_paths, len(pre))
    sdid_spread = sdid_placebo(sdid, donor_paths, len(pre))
    record |= {
        "status": "estimated",
        "weights": {g: w for g, w in treated.weights.items() if w > 1e-6},
        "pre_rmspe": treated.pre_rmspe,
        "mean_post_gap": treated.mean_post_gap,
        "theta": treated.mean_post_gap / benchmark,
        "theta_january": gaps[0] / path[0] if path[0] else math.nan,
        "theta_second_half": mean([gaps[k] for k in half]) / mean([path[k] for k in half]),
        "placebo_rank": test.rmspe_ratio_rank,
        "placebo_p_value": test.p_value,
        "placebo_theta": placebo_theta,
        "placebo_theta_se": math.sqrt(mean([(v - centre) ** 2 for v in values])),
        "sdid_theta": sdid.tau / benchmark,
        "sdid_placebo_theta_se": sdid_spread.standard_error / abs(benchmark),
        "sdid_rank": sdid_spread.rank,
        "within_country": within_country(
            outcome,
            shock,
            geo,
            donors,
            cls,
            cast(Sequence[str], config["food_classes"]),
            window,
            pre,
            post,
            limit,
        ),
        "path": [
            {
                "month": months[t],
                "treated": series[geo][k],
                "synthetic": treated.synthetic[k],
                "full_pass_through": treated.synthetic[k]
                + (path[k - len(pre)] if k >= len(pre) else 0.0),
            }
            for k, t in enumerate(window)
        ],
    }
    within = record["within_country"]
    if within["status"] == "estimated":
        within["theta"] = within["gap"] / benchmark
    return record


# ---------------------------------------------------------------------------
# EU panel


def eu_panel(
    shared: ModuleType,
    price: Mapping[Key, Sequence[float | None]],
    shock: Mapping[Key, Sequence[float | None]],
    months: Sequence[str],
    config: Mapping[str, Any],
    seed: int,
) -> dict[str, Any]:
    """Every soft-drink tax event under the Part 2 definition, with per-event and pooled rho."""
    spec = cast(Mapping[str, Any], config["panel"])
    cls = str(config["outcome_class"])
    pre, post = int(spec["pre"]), int(spec["post"])
    horizons = pre + post + 1
    events = shared.find_events(
        price,
        shock,
        {cls},
        threshold=float(spec["threshold"]),
        other=float(spec["other"]),
        window=int(spec["window"]),
        pre=pre,
        post=post,
        minimum_controls=int(spec["minimum_controls"]),
    )
    threshold = float(spec["threshold"])
    rows = []
    groups: dict[str, list[Any]] = {"drink-specific": [], "general": []}
    for event in events:
        others = sum(
            1
            for (g, c), s in shock.items()
            if g == event.geo
            and c != cls
            and s[event.month] is not None
            and abs(cast(float, s[event.month])) >= threshold
        )
        group = "drink-specific" if others < int(spec["specific_max_other_classes"]) else "general"
        groups[group].append(event)
        rho = shared.pass_through([event], horizons)
        rows.append(
            {
                "geo": event.geo,
                "month": months[event.month],
                "shock": event.shock,
                "controls": event.controls,
                "other_classes_shocked": others,
                "group": group,
                "rho0": rho[pre],
                "rho6": rho[pre + 6],
                "rho12": rho[pre + 12],
            }
        )
    pooled: dict[str, Any] = {}
    for name, members in [("all", events), *groups.items()]:
        increases = [e for e in members if e.shock > 0]
        if len(increases) < 2:
            continue
        summary = shared.summarise(increases, horizons)
        band = shared.bootstrap(
            increases,
            horizons,
            int(spec["bootstrap_replications"]),
            seed,
            cast(Sequence[float], spec["bootstrap_interval"]),
        )
        pooled[name] = {
            "increases": len(increases),
            **{f"rho{h}": summary["rho_increase"][pre + h] for h in (0, 6, 12)},
            **{
                f"rho{h}_interval": [
                    band.lower["increase"][pre + h],
                    band.upper["increase"][pre + h],
                ]
                for h in (0, 6, 12)
            },
        }
    return {"events": rows, "pooled_increases": pooled}


# ---------------------------------------------------------------------------
# Figures


def draw_figures(
    output: Path, cases: Sequence[Mapping[str, Any]], panel: Mapping[str, Any]
) -> None:
    from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

    figure_module = import_module("matplotlib.figure")
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    blue, red, grey = "#1f4e79", "#b5402a", "#7a7a7a"
    estimated = [c for c in cases if c.get("status") == "estimated"]

    def new_figure(profile: FigureProfile) -> Any:
        return figure_module.Figure(
            figsize=(profile.width_inches, profile.height_inches), layout="constrained"
        )

    meta_paths = FigureMetadata(
        figure_id="soft-drink-prices-poland-spain",
        title="Soft-drink prices in Poland and Spain against a synthetic control",
        caption=(
            "Seasonally adjusted log index of the HICP class mineral waters, soft drinks and "
            "juices (CP0122), its synthetic control from member states without soft-drink tax "
            "changes, and the path that full pass-through of the January 2021 tax would "
            "produce, in log points relative to the 2018 to 2020 average."
        ),
        alt_text="Two panels of monthly lines from 2018 to 2021 with a step in January 2021.",
        source="Eurostat prc_hicp_midx and prc_hicp_cind, own calculations.",
        data_kind="empirical",
    )

    def draw_paths(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(len(estimated), 1, sharex=True, squeeze=False)[:, 0]
        for axis, case in zip(axes, estimated, strict=True):
            points = case["path"]
            xs = list(range(len(points)))
            axis.plot(
                xs, [100 * p["treated"] for p in points], color=red, lw=1.8, label=case["label"]
            )
            axis.plot(
                xs,
                [100 * p["synthetic"] for p in points],
                color=blue,
                lw=1.4,
                label="Synthetic control",
            )
            axis.plot(
                xs,
                [100 * p["full_pass_through"] for p in points],
                color=grey,
                lw=1.2,
                ls="--",
                label="Synthetic plus full pass-through",
            )
            start = next(k for k, p in enumerate(points) if p["month"] == "2021-01")
            axis.axvline(start - 0.5, color="#444444", lw=0.8, ls=":")
            axis.set_ylabel(f"{case['label']}\nlog points", fontsize=profile.font_points)
            axis.grid(alpha=0.25)
            axis.legend(frameon=False, fontsize=profile.font_points - 1, loc="upper left")
            ticks = [k for k, p in enumerate(points) if p["month"].endswith("-01")]
            axis.set_xticks(ticks, [points[k]["month"][:4] for k in ticks])
        if profile.show_title:
            axes[0].set_title(meta_paths.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta_paths, draw_paths, height_ratio=0.8)

    events = sorted(panel["events"], key=lambda e: e["rho12"])
    meta_panel = FigureMetadata(
        figure_id="soft-drink-tax-events",
        title="Soft-drink tax changes in the EU: share in prices after twelve months",
        caption=(
            "Cumulative pass-through twelve months after each tax change of at least one log "
            "point in class CP0122, relative to the same class in member states without a tax "
            "change. Red: changes specific to drinks. Grey: changes within broad tax reforms. "
            "The mechanical shock in log points is in brackets. Values beyond plus or minus 3 "
            "are drawn at the edge with their value."
        ),
        alt_text="Horizontal dot plot of pass-through by country and month of the tax change.",
        source="Eurostat prc_hicp_midx and prc_hicp_cind, own calculations.",
        data_kind="empirical",
    )

    def draw_panel(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        limit = 3.0
        for position, event in enumerate(events):
            colour = red if event["group"] == "drink-specific" else grey
            value = event["rho12"]
            if abs(value) <= limit:
                axes.plot(value, position, "o", color=colour, ms=5)
                continue
            # Off-scale events are drawn at the edge with their value written next to them.
            edge = math.copysign(limit, value)
            axes.plot(edge, position, ">" if value > 0 else "<", color=colour, ms=6)
            axes.annotate(
                f"{value:.1f}",
                (edge, position),
                xytext=(-6 if value > 0 else 6, 0),
                textcoords="offset points",
                ha="right" if value > 0 else "left",
                va="center",
                fontsize=profile.font_points - 2,
            )
        axes.set_xlim(-limit - 0.2, limit + 0.2)
        axes.set_yticks(
            range(len(events)),
            [f"{e['geo']} {e['month']} ({100 * e['shock']:+.1f})" for e in events],
            fontsize=profile.font_points - 2,
        )
        axes.axvline(1, color="#444444", lw=0.8)
        axes.axvline(0, color="#444444", lw=0.6, ls=":")
        axes.plot([], [], "o", color=red, label="Drink-specific")
        axes.plot([], [], "o", color=grey, label="Broad tax reform")
        axes.legend(frameon=False, fontsize=profile.font_points - 1, loc="lower right")
        axes.set_xlabel("Pass-through after twelve months (1 = full)")
        axes.grid(axis="x", alpha=0.25)
        if profile.show_title:
            axes.set_title(meta_panel.title, fontsize=profile.font_points + 2)
        return figure

    export_pair(figures, meta_panel, draw_panel, height_ratio=0.9)


# ---------------------------------------------------------------------------
# Main


def rounded(value: Any) -> Any:
    if isinstance(value, float):
        return None if math.isnan(value) else round(value, 6)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return value


def main(argv: Sequence[str] | None = None, *, with_figures: bool = True) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--registry-root", type=Path)
    source.add_argument("--inputs", type=Path, help="Offline SDK report written by the runner")
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    shared = part2()
    rows = shared.input_rows(config, args.registry_root, args.inputs)
    months = shared.month_range(str(config["first_month"]), str(config["last_month"]))
    price = shared.logs_from_rows(rows["prices"], months)
    constant = shared.logs_from_rows(rows["constant_tax"], months)
    weights = shared.weights_from_rows(rows["weights"][0])
    shock = shared.shocks(price, constant)
    pre_first, pre_last = (months.index(m) for m in config["pre_period"])
    pre = list(range(pre_first, pre_last + 1))
    wanted = {str(config["outcome_class"]), *cast(Sequence[str], config["food_classes"])}
    outcome: dict[Key, list[float | None]] = {}
    for (geo, cls), series in price.items():
        if cls in wanted and all(series[t] is not None for t in pre):
            outcome[(geo, cls)] = seasonal_outcome(series, months, pre)

    cases_config = cast(Sequence[Mapping[str, Any]], config["cases"])
    treated_geos = {str(c["geo"]) for c in cases_config}
    cases = [
        run_case(case, price, outcome, shock, months, config, treated_geos) for case in cases_config
    ]
    for case in cases:
        case["class_weight_per_mille"] = weights.get(
            (case["geo"], str(config["outcome_class"]), str(config["weights_year"]))
        )
    panel = eu_panel(shared, price, shock, months, config, args.seed)

    output: Path = args.output_dir
    (output / "results").mkdir(parents=True, exist_ok=True)
    with (output / "results" / "case-paths.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["geo", "month", "treated", "synthetic", "full_pass_through"])
        for case in cases:
            for point in case.get("path", []):
                writer.writerow(
                    [
                        case["geo"],
                        point["month"],
                        round(point["treated"], 6),
                        round(point["synthetic"], 6),
                        round(point["full_pass_through"], 6),
                    ]
                )
    with (output / "results" / "eu-events.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        fields = [
            "geo",
            "month",
            "shock",
            "controls",
            "other_classes_shocked",
            "group",
            "rho0",
            "rho6",
            "rho12",
        ]
        writer.writerow(fields)
        for row in panel["events"]:
            writer.writerow(
                [round(v, 6) if isinstance(v, float) else v for v in (row[f] for f in fields)]
            )
    estimates = {
        "study_id": "eu-tax-incidence",
        "analysis_id": "soft-drink-taxes",
        **shared.provenance(config, args.inputs),
        "seed": args.seed,
        "cases": [{k: v for k, v in c.items() if k != "path"} for c in cases],
        "eu_panel": panel,
    }
    (output / "results" / "estimates.json").write_text(
        json.dumps(rounded(estimates), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if with_figures:
        draw_figures(output, cases, panel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
