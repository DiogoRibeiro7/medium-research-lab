"""Publication figures for Part 7, drawn from results.json only.

python figures.py --results /path/to/results.json --output /path/to/new-dir

Each figure is drawn twice by export_pair: for Medium (PNG, with title) and for
print (PDF, 117 mm wide, no title).
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SURFACE = "#ffffff"
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
NAMES = {"E": "Employed", "U": "Unemployed", "N": "Not in the\nlabour force"}
SHORT = {"E": "employed", "U": "unemployed", "N": "out of the labour force"}
DURATIONS = ("00-04", "05-14", "15-26", "27-52", "53+")
DURATION_LABELS = ("Under 5", "5-14", "15-26", "27-52", "53 or more")
CPS = (
    "US Census Bureau, Current Population Survey basic monthly public-use files, January 2024 to "
    "September 2026 (October 2025 not collected), adults aged 16 to 74 linked across months"
)
EUROSTAT = (
    "Eurostat, lfsi_long_q, seasonally adjusted, ages 15 to 74, dataset updated 10 December 2026"
)
COUNTRIES = {
    "EU27_2020": "EU-27",
    "DE": "Germany",
    "FR": "France",
    "IT": "Italy",
    "ES": "Spain",
    "PL": "Poland",
    "NL": "Netherlands",
    "SE": "Sweden",
}


def new_figure(profile: FigureProfile) -> Any:
    figure_module = import_module("matplotlib.figure")
    return figure_module.Figure(
        figsize=(profile.width_inches, profile.height_inches), dpi=profile.dpi, layout="constrained"
    )


def finish(figure: Any, profile: FigureProfile, title: str) -> Any:
    if profile.show_title:
        figure.suptitle(title, color=TEXT, x=0.01, ha="left", fontweight="bold")
    return figure


def chrome(axes: Any, grid_axis: str = "x") -> None:
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    axes.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    axes.set_axisbelow(True)


def pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def figure_diagram(results: dict[str, Any], output: Path) -> None:
    p = results["monthly"]["weighted"]
    shares = results["stocks"]["pooled"]["shares"]
    title = "One month in the US labour market: the three-state transition matrix"
    meta = FigureMetadata(
        figure_id="monthly-transition-diagram",
        title=title,
        caption=(
            "Monthly transition probabilities between employment, unemployment and being out of "
            "the labour force, weighted with the composite weight of the origin month and pooled "
            f"over {results['monthly']['links']:,} one-month links. Each box shows the share of "
            "adults in that state and the chance of still being in it a month later. Source: "
            + CPS
            + ". Own calculations."
        ),
        alt_text=(
            "Three boxes joined by arrows. From one month to the next, "
            f"{pct(p['E']['E'])} of the employed stay employed and {pct(p['N']['N'])} of those out "
            f"of the labour force stay out, but only {pct(p['U']['U'])} of the unemployed are "
            f"still unemployed: {pct(p['U']['E'])} find work and {pct(p['U']['N'])} leave the "
            "labour force."
        ),
        source=CPS,
        data_kind="empirical",
    )
    positions = {"E": (0.18, 0.70), "N": (0.82, 0.70), "U": (0.50, 0.16)}

    def draw(profile: FigureProfile) -> Any:
        patches = import_module("matplotlib.patches")
        figure = new_figure(profile)
        axes = figure.subplots()
        axes.set_xlim(0, 1)
        axes.set_ylim(0, 1)
        axes.set_axis_off()
        width, height = 0.27, 0.22
        for state, (x, y) in positions.items():
            box = patches.FancyBboxPatch(
                (x - width / 2, y - height / 2),
                width,
                height,
                boxstyle="round,pad=0.01,rounding_size=0.03",
                facecolor="#eef4fc" if state != "U" else "#fdeee4",
                edgecolor=PALETTE[0] if state != "U" else PALETTE[1],
                linewidth=1.4,
            )
            axes.add_patch(box)
            axes.text(
                x,
                y + 0.045,
                NAMES[state].replace("\n", " ") if state != "N" else "Not in labour force",
                ha="center",
                va="center",
                color=TEXT,
                fontweight="bold",
                fontsize=profile.font_points,
            )
            axes.text(
                x,
                y - 0.035,
                f"{pct(shares[state])} of adults\nstay: {pct(p[state][state])}",
                ha="center",
                va="center",
                color=TEXT_SECONDARY,
                fontsize=profile.font_points - 1,
                linespacing=1.3,
            )
        pairs = (
            ("E", "N", 0.0),
            ("N", "E", 0.0),
            ("E", "U", 0.0),
            ("U", "E", 0.0),
            ("N", "U", 0.0),
            ("U", "N", 0.0),
        )
        for a, b, _ in pairs:
            (x0, y0), (x1, y1) = positions[a], positions[b]
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy)
            ux, uy = dx / length, dy / length
            nx, ny = -uy, ux
            offset = 0.028
            shrink_x, shrink_y = width / 2 + 0.01, height / 2 + 0.01
            t0 = min(shrink_x / abs(ux) if ux else 9, shrink_y / abs(uy) if uy else 9)
            start = (x0 + ux * t0 + nx * offset, y0 + uy * t0 + ny * offset)
            end = (x1 - ux * t0 + nx * offset, y1 - uy * t0 + ny * offset)
            arrow = patches.FancyArrowPatch(
                start,
                end,
                arrowstyle="-|>",
                mutation_scale=10,
                color=TEXT_SECONDARY,
                linewidth=1.1,
                shrinkA=0,
                shrinkB=0,
            )
            axes.add_patch(arrow)
            mx, my = (start[0] + end[0]) / 2 + nx * 0.045, (start[1] + end[1]) / 2 + ny * 0.045
            axes.text(
                mx,
                my,
                pct(p[a][b]),
                ha="center",
                va="center",
                color=TEXT,
                fontsize=profile.font_points - 1,
                bbox={"boxstyle": "round,pad=0.15", "facecolor": SURFACE, "edgecolor": "none"},
            )
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_three_month(results: dict[str, Any], output: Path) -> None:
    paths = results["paths"]
    observed = paths["observed_three_month"]
    intervals = paths["observed_three_month_intervals"]
    models = {m["name"]: m["three_month"] for m in paths["models"]}
    series = (
        ("Markov chain", "Markov chain (monthly matrix cubed)", PALETTE[1], "o"),
        ("Mover-stayer", "Mover-stayer", PALETTE[0], "s"),
        ("Mixture of two Markov chains", "Mixture of two chains", PALETTE[2], "D"),
    )
    panels = (
        ("Starting unemployed", (("U", "U"), ("U", "E"), ("U", "N"))),
        ("Starting employed or out", (("E", "N"), ("N", "E"), ("N", "U"), ("E", "U"))),
    )
    labels = {
        ("U", "U"): "Still unemployed",
        ("U", "E"): "Employed",
        ("U", "N"): "Out of labour force",
        ("E", "N"): "Employed to out",
        ("N", "E"): "Out to employed",
        ("N", "U"): "Out to unemployed",
        ("E", "U"): "Employed to unemployed",
    }
    title = "Where people are three months later: observed against three models"
    meta = FigureMetadata(
        figure_id="three-month-observed-vs-models",
        title=title,
        caption=(
            f"For {paths['persons']:,} adults followed through all four months of a CPS rotation "
            "block, the share in each state three months after the first interview (black, with "
            "95% Wilson intervals), against the prediction of a Markov chain fitted to the same "
            "people's monthly moves (the monthly matrix cubed), a mover-stayer model and a "
            "mixture of two Markov chains, both fitted by the EM algorithm to the four-month "
            "paths. Unweighted. Source: " + CPS + ". Own calculations."
        ),
        alt_text=(
            f"Of those unemployed at the start, {pct(observed['U']['U'])} are still unemployed "
            "three months later. The Markov chain predicts "
            f"{pct(models['Markov chain']['U']['U'])}, the mover-stayer model "
            f"{pct(models['Mover-stayer']['U']['U'])} and the mixture of two chains "
            f"{pct(models['Mixture of two Markov chains']['U']['U'])}. The Markov chain also "
            f"predicts that {pct(models['Markov chain']['N']['E'])} of those out of the labour "
            "force "
            f"are employed three months later, against {pct(observed['N']['E'])} observed."
        ),
        source=CPS,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes_list = figure.subplots(2, 1, gridspec_kw={"height_ratios": (3, 4)})
        for axes, (panel, cells) in zip(axes_list, panels, strict=True):
            n = len(cells)
            for row, (a, b) in enumerate(cells):
                y = n - 1 - row
                ci = intervals[a][b]
                axes.fill_betweenx(
                    [y - 0.36, y + 0.36], 100 * ci["low"], 100 * ci["high"], color=GRID, linewidth=0
                )
                axes.plot(
                    [100 * observed[a][b]] * 2,
                    [y - 0.36, y + 0.36],
                    color=TEXT,
                    linewidth=1.6,
                    label="Observed" if row == 0 else None,
                )
                for k, (name, label, colour, marker) in enumerate(series):
                    axes.plot(
                        100 * models[name][a][b],
                        y + 0.22 * (1 - k),
                        marker=marker,
                        markersize=5.5,
                        color=colour,
                        linestyle="none",
                        markeredgecolor=SURFACE,
                        markeredgewidth=0.6,
                        label=label if row == 0 else None,
                    )
            axes.set_yticks(range(n - 1, -1, -1), [labels[c] for c in cells])
            axes.set_ylim(-0.6, n - 0.4)
            axes.set_xlim(0, None)
            axes.set_title(panel, loc="left", fontsize=profile.font_points, color=TEXT)
            chrome(axes)
        axes_list[1].set_xlabel("Share three months later (%)")
        handles, names = axes_list[0].get_legend_handles_labels()
        figure.legend(
            handles,
            names,
            loc="outside lower center",
            ncol=2,
            frameon=False,
            fontsize=profile.font_points - 1,
        )
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.95)


def figure_duration(results: dict[str, Any], output: Path) -> None:
    duration = results["duration"]
    title = "The longer someone has been unemployed, the less likely a job next month"
    first, last = duration[DURATIONS[0]], duration[DURATIONS[-1]]
    meta = FigureMetadata(
        figure_id="unemployment-exit-by-duration",
        title=title,
        caption=(
            "Share of unemployed adults who are employed, or out of the labour force, a month "
            "later, by how long they had been unemployed (weeks, as reported in the first month). "
            "Weighted with the composite weight. Bars are 95% intervals from the unweighted "
            "counts. Source: " + CPS + ". Own calculations."
        ),
        alt_text=(
            f"The chance of being employed a month later falls from {pct(first['weighted']['E'])} "
            f"for those unemployed under five weeks to {pct(last['weighted']['E'])} for those "
            f"unemployed a year or more. The chance of leaving the labour force moves less, from "
            f"{pct(first['weighted']['N'])} to {pct(last['weighted']['N'])}."
        ),
        source=CPS,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots()
        xs = list(range(len(DURATIONS)))
        for state, colour, label, shift in (
            ("E", PALETTE[0], "Employed next month", -0.04),
            ("N", PALETTE[1], "Out of the labour force next month", 0.04),
        ):
            ys, errors = [], []
            for band in DURATIONS:
                share = duration[band]["weighted"][state]
                n = duration[band]["links"]
                ys.append(100 * share)
                errors.append(100 * 1.96 * math.sqrt(share * (1 - share) / n))
            axes.errorbar(
                [x + shift for x in xs],
                ys,
                yerr=errors,
                color=colour,
                marker="o",
                markersize=5,
                linewidth=1.6,
                capsize=0,
                label=label,
            )
        axes.set_xticks(xs, DURATION_LABELS)
        axes.set_xlabel("Weeks unemployed in the first month")
        axes.set_ylabel("Share a month later (%)")
        axes.set_ylim(0, None)
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_second_order(results: dict[str, Any], output: Path) -> None:
    paths = results["paths"]
    second = paths["second_order_observed"]
    counts = paths["second_order_counts"]
    markov = paths["monthly"]
    test = paths["second_order_test"]
    panels = (
        ("Unemployed this month: share employed next month", "U", "E"),
        ("Out of the labour force this month: share unemployed next month", "N", "U"),
    )
    title = "Next month depends on last month: the first-order Markov property fails"
    meta = FigureMetadata(
        figure_id="next-month-by-previous-state",
        title=title,
        caption=(
            "From the four-month paths: among adults unemployed this month, the share employed "
            "next month, and among those out of the labour force this month, the share unemployed "
            "next month, by their state last month. The dashed line is what a first-order Markov "
            "chain assumes for everyone. Likelihood ratio test of a first-order against a "
            f"second-order chain: G2 = {test['g2']:,.0f} on {test['df']} degrees of freedom. "
            "Unweighted. Source: " + CPS + ". Own calculations."
        ),
        alt_text=(
            f"Of those unemployed this month, {pct(second['EU']['E'])} of those who were employed "
            f"last month have a job next month, against {pct(second['UU']['E'])} of those already "
            f"unemployed last month and {pct(second['NU']['E'])} of those who were out of the "
            "labour force. Of those out of the labour force this month, "
            f"{pct(second['UN']['U'])} of those "
            f"who were unemployed last month are unemployed again next month, against "
            f"{pct(second['NN']['U'])} of those who were already out."
        ),
        source=CPS,
        data_kind="empirical",
    )
    last_labels = {"E": "Employed last month", "U": "Unemployed last month", "N": "Out last month"}

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes_list = figure.subplots(2, 1)
        for axes, (panel, now, nxt) in zip(axes_list, panels, strict=True):
            ys = []
            for row, before in enumerate(("E", "U", "N")):
                share = second[f"{before}{now}"][nxt]
                n = counts[f"{before}{now}"]
                y = 2 - row
                ys.append(y)
                axes.barh(y, 100 * share, height=0.62, color=PALETTE[0])
                half = 100 * 1.96 * math.sqrt(share * (1 - share) / n)
                axes.plot([100 * share - half, 100 * share + half], [y, y], color=TEXT, linewidth=1)
                axes.annotate(
                    f"{pct(share)}  (n = {n:,})",
                    (100 * share + half, y),
                    xytext=(4, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=profile.font_points - 1,
                    color=TEXT_SECONDARY,
                    zorder=4,
                    bbox={"boxstyle": "round,pad=0.12", "facecolor": SURFACE, "edgecolor": "none"},
                )
            axes.axvline(
                100 * markov[now][nxt], color=TEXT, linestyle="--", linewidth=0.9, zorder=1
            )
            axes.set_yticks([2, 1, 0], [last_labels[s] for s in ("E", "U", "N")])
            axes.set_title(panel, loc="left", fontsize=profile.font_points, color=TEXT)
            axes.set_xlim(0, 70)
            chrome(axes)
        axes_list[1].set_xlabel("Share next month (%); dashed line: first-order Markov chain")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.75)


def figure_us_eu(results: dict[str, Any], output: Path) -> None:
    us = results["quarterly_us"]
    eu = results["eurostat"]["geos"]
    rows = [("US", "United States (CPS)", us["matrix"])]
    rows += [
        (code, COUNTRIES[code], eu[code]["matrix"]) for code in COUNTRIES if "matrix" in eu[code]
    ]
    rows.sort(key=lambda r: r[2]["U"]["E"])
    title = "Leaving unemployment within a quarter: the United States against the EU"
    meta = FigureMetadata(
        figure_id="quarterly-flows-us-eu",
        title=title,
        caption=(
            "Share of the unemployed who are employed three months later (left) and of the "
            "employed who are unemployed three months later (right). United States: CPS adults "
            "aged 16 to 74 linked three months apart, origin months January 2024 to June 2026, "
            "weighted, with the monthly matrix cubed as a hollow marker. EU: quarter-on-quarter "
            "flows, persons aged 15 to 74, summed over the pairs ending 2024-Q2 to 2026-Q3. "
            "Sources: " + CPS + "; " + EUROSTAT + ". Own calculations."
        ),
        alt_text=(
            f"In the United States {pct(us['matrix']['U']['E'])} of the unemployed are employed "
            f"three months later, against {pct(eu['EU27_2020']['matrix']['U']['E'])} in the EU-27, "
            f"from {pct(eu['IT']['matrix']['U']['E'])} in Italy to "
            f"{pct(eu['NL']['matrix']['U']['E'])} in the Netherlands. Cubing the US monthly matrix "
            f"would give {pct(us['monthly_cubed']['U']['E'])}."
        ),
        source=CPS + "; " + EUROSTAT,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes_list = figure.subplots(1, 2, sharey=True, gridspec_kw={"width_ratios": (1.25, 1)})
        for axes, (a, b, label) in zip(
            axes_list,
            (("U", "E", "Unemployed to employed (%)"), ("E", "U", "Employed to unemployed (%)")),
            strict=True,
        ):
            for y, (code, _, matrix) in enumerate(rows):
                colour = (
                    PALETTE[1] if code == "US" else (PALETTE[0] if code != "EU27_2020" else TEXT)
                )
                axes.plot([0, 100 * matrix[a][b]], [y, y], color=GRID, linewidth=1, zorder=1)
                axes.plot(
                    100 * matrix[a][b],
                    y,
                    marker="o",
                    markersize=6,
                    color=colour,
                    linestyle="none",
                    zorder=2,
                )
                if code == "US":
                    cubed = us["monthly_cubed"][a][b]
                    axes.plot(
                        100 * cubed,
                        y,
                        marker="o",
                        markersize=6,
                        markerfacecolor="none",
                        markeredgecolor=colour,
                        linestyle="none",
                        zorder=2,
                    )
            axes.set_xlabel(label)
            axes.set_xlim(0, None)
            chrome(axes)
        axes_list[0].set_yticks(range(len(rows)), [name for _, name, _ in rows])
        lines = import_module("matplotlib.lines")
        handles = [
            lines.Line2D(
                [],
                [],
                marker="o",
                markersize=6,
                color=PALETTE[1],
                linestyle="none",
                label="US, linked three months apart",
            ),
            lines.Line2D(
                [],
                [],
                marker="o",
                markersize=6,
                markerfacecolor="none",
                markeredgecolor=PALETTE[1],
                linestyle="none",
                label="US, monthly matrix cubed",
            ),
        ]
        figure.legend(
            handles=handles,
            frameon=False,
            loc="outside lower center",
            ncol=2,
            fontsize=profile.font_points - 1,
        )
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.68)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_diagram(results, args.output)
    figure_three_month(results, args.output)
    figure_duration(results, args.output)
    figure_second_order(results, args.output)
    figure_us_eu(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
