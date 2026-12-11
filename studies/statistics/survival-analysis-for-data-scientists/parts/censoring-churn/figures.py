"""Publication figures for Part 1, drawn from results.json only.

python figures.py --results /path/to/results.json --output /path/to/new-dir

Each figure is drawn twice by export_pair: for Medium (PNG, with title) and for
print (PDF, 117 mm wide, no title).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import date, timedelta
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"
SEQUENTIAL = ("#84b9f3", "#338ced", "#1b64be", "#0e3d7e")
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
SOURCE = "Source: Online Retail II, UCI Machine Learning Repository (CC BY 4.0). Own calculations."
NEW_FROM = date(2010, 12, 1)
MONTHS = "JFMAMJJASOND"


def new_figure(profile: FigureProfile) -> Any:
    """A headless Matplotlib figure."""
    figure_module = import_module("matplotlib.figure")
    return figure_module.Figure(
        figsize=(profile.width_inches, profile.height_inches), dpi=profile.dpi, layout="constrained"
    )


def finish(figure: Any, profile: FigureProfile, title: str) -> Any:
    """Title on the Medium version only."""
    if profile.show_title:
        figure.suptitle(title, color=TEXT, x=0.01, ha="left", fontweight="bold")
    return figure


def chrome(axes: Any, grid_axis: str = "y") -> None:
    """Recessive axes: light grid on one axis, no top or right spine."""
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(TEXT_SECONDARY)
    axes.tick_params(colors=TEXT_SECONDARY)
    axes.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    axes.set_axisbelow(True)


def percent_axis(axes: Any, top: float = 1.0) -> None:
    """A 0 to top axis labelled in percent."""
    ticker = import_module("matplotlib.ticker")
    axes.set_ylim(0, top)
    axes.yaxis.set_major_formatter(ticker.PercentFormatter(1.0, decimals=0))


def month_ticks(axes: Any, until_day: int) -> None:
    """Ticks at the first of each month from December 2010, labelled with initials."""
    days, labels = [], []
    current = NEW_FROM
    while (current - NEW_FROM).days <= until_day:
        days.append((current - NEW_FROM).days)
        label = MONTHS[current.month - 1]
        labels.append(f"{label}\n{current.year}" if current.month in (1, 12) else label)
        current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    axes.set_xticks(days, labels)


def figure_follow_up(results: dict[str, Any], output: Path) -> None:
    """Every new customer: when they arrived and when they bought again or the data ended."""
    points = results["new_customers"]["follow_up"]
    n = results["new_customers"]["n"]
    repeaters = results["new_customers"]["repeaters"]
    title = "Each new customer, followed until a second purchase or the end of the data"
    meta = FigureMetadata(
        figure_id="follow-up",
        title=title,
        caption=(
            f"Each of the {n} customers whose first purchase fell between 1 December 2010 and "
            "9 December 2011: the date of the first purchase and the days until the second "
            f"({repeaters} customers) or until the data end on 9 December 2011 ({n - repeaters} "
            "customers, censored). Censored customers sit on the line, and customers who arrived "
            "late cannot sit above it. " + SOURCE
        ),
        alt_text=(
            "Scatter plot. Blue dots for customers who bought again fill the area below a "
            "falling diagonal line that marks the end of the data. Orange rings for customers "
            "not yet seen again lie on that line, and the line falls towards zero for customers "
            "who arrived in late 2011."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        size = 9 if profile.show_title else 3
        events = [p for p in points if p[2]]
        censored = [p for p in points if not p[2]]
        axes.scatter(
            [p[0] for p in events],
            [p[1] for p in events],
            s=size,
            color=BLUE,
            alpha=0.6,
            linewidths=0,
            label="bought again (event)",
        )
        axes.scatter(
            [p[0] for p in censored],
            [p[1] for p in censored],
            s=size * 1.6,
            facecolors="none",
            edgecolors=ORANGE,
            linewidths=0.6,
            label="not yet seen again (censored)",
        )
        last = max(p[0] + p[1] for p in censored)
        axes.plot([0, last], [last, 0], color=TEXT_SECONDARY, linewidth=0.8, linestyle="--")
        axes.text(
            last * 0.56,
            last * 0.47,
            "end of the data",
            rotation=-33,
            color=TEXT_SECONDARY,
            fontsize=profile.font_points - 1,
            ha="center",
            va="bottom",
        )
        month_ticks(axes, last)
        axes.set_xlim(-5, last + 5)
        axes.set_ylim(0, 380)
        axes.set_ylabel("Days from first to second purchase")
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.62)


def figure_cohorts(results: dict[str, Any], output: Path) -> None:
    """Repeat within 30 and 90 days by month of first purchase, three ways."""
    cohorts = [c for c in results["cohorts"] if c["month"] != "2011-12"]
    title = "Share buying again within 30 and 90 days, by month of first purchase"
    meta = FigureMetadata(
        figure_id="cohort-repeat",
        title=title,
        caption=(
            "Share of new customers who made a second purchase within 30 days (left) and 90 days "
            "(right) of the first, by month of the first purchase, computed three ways: counting "
            "customers not yet seen again as non-repeaters (naive), keeping only customers "
            "followed for the whole window (complete cases), and Kaplan-Meier with a 95% "
            "interval. December 2011 (28 customers, at most 8 days of data) is left out. " + SOURCE
        ),
        alt_text=(
            "Two panels of lines by month from December 2010 to November 2011. Up to August 2011 "
            "the three estimates coincide. In the last months the naive line falls away, to 26% "
            "at 90 days for November, while the other two stop where no customer was followed "
            "long enough."
        ),
        source=SOURCE,
        data_kind="empirical",
    )
    labels = [MONTHS[int(c["month"][5:]) - 1] for c in cohorts]

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        panels = figure.subplots(1, 2, sharey=True)
        x = list(range(len(cohorts)))
        for axes, horizon in zip(panels, ("30", "90"), strict=True):
            rows = [c[horizon] for c in cohorts]
            km = [(i, r["kaplan_meier"]) for i, r in zip(x, rows, strict=True) if r["kaplan_meier"]]
            axes.fill_between(
                [i for i, _ in km],
                [k["lo"] for _, k in km],
                [k["hi"] for _, k in km],
                color=BLUE,
                alpha=0.15,
                linewidth=0,
            )
            axes.plot(
                [i for i, _ in km],
                [k["value"] for _, k in km],
                color=BLUE,
                marker="o",
                markersize=3.5,
                linewidth=1.6,
                label="Kaplan-Meier",
            )
            cc = [(i, r["complete_case"]) for i, r in zip(x, rows, strict=True)]
            cc = [(i, v) for i, v in cc if v is not None]
            axes.plot(
                [i for i, _ in cc],
                [v for _, v in cc],
                color=AQUA,
                marker="s",
                markersize=3,
                linewidth=1.2,
                linestyle="--",
                label="complete cases",
            )
            axes.plot(
                x,
                [r["naive"] for r in rows],
                color=ORANGE,
                marker="^",
                markersize=3.5,
                linewidth=1.2,
                linestyle=":",
                label="naive",
            )
            axes.set_xticks(x, labels)
            axes.set_title(
                f"Within {horizon} days", loc="left", color=TEXT, fontsize=profile.font_points
            )
            percent_axis(axes, 0.75)
            chrome(axes, "y")
        panels[0].set_ylabel("Share with a second purchase")
        figure.supxlabel(
            "Month of first purchase, December 2010 to November 2011",
            color=TEXT_SECONDARY,
            fontsize=profile.font_points,
        )
        panels[1].legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.5)


def figure_curve(results: dict[str, Any], output: Path) -> None:
    """Kaplan-Meier repeat curve against the share repeated so far."""
    block = results["new_customers"]
    curve = block["curve"]
    naive = block["naive_share"]
    horizons = block["horizons"]
    median = block["median_days"]
    title = "Time to a second purchase: Kaplan-Meier against the share seen so far"
    meta = FigureMetadata(
        figure_id="kaplan-meier",
        title=title,
        caption=(
            f"Share of the {block['n']} new customers with a second purchase within t days of "
            "the first: Kaplan-Meier estimate with a 95% log-log interval, and the share of all "
            "customers seen to buy again by day t, which treats every censored customer as a "
            f"customer who never returns. The Kaplan-Meier median is {median} days. " + SOURCE
        ),
        alt_text=(
            "Two rising curves over 365 days. The Kaplan-Meier curve reaches "
            f"{horizons['90']['repeat']:.0%} at 90 days and {horizons['365']['repeat']:.0%} at "
            "365. The naive share rises more slowly and flattens near "
            f"{naive[-1][1]:.0%}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        days = [p[0] for p in curve]
        axes.plot(
            days,
            [1 - p[1] for p in curve],
            color=BLUE,
            linewidth=1.8,
            label="Kaplan-Meier",
            drawstyle="steps-post",
        )
        bands = [(int(h), v) for h, v in horizons.items()]
        axes.errorbar(
            [h for h, _ in bands],
            [v["repeat"] for _, v in bands],
            yerr=[
                [v["repeat"] - v["lo"] for _, v in bands],
                [v["hi"] - v["repeat"] for _, v in bands],
            ],
            fmt="none",
            ecolor=BLUE,
            elinewidth=1.0,
            capsize=2,
        )
        axes.plot(
            [p[0] for p in naive],
            [p[1] for p in naive],
            color=ORANGE,
            linewidth=1.4,
            linestyle="--",
            label="share seen to buy again (naive)",
            drawstyle="steps-post",
        )
        if median is not None:
            axes.axvline(median, color=TEXT_SECONDARY, linewidth=0.6, linestyle=":")
            axes.text(
                median + 4,
                0.06,
                f"median {median} days",
                color=TEXT_SECONDARY,
                fontsize=profile.font_points - 1,
            )
        axes.set_xlim(0, 365)
        axes.set_xticks([0, 30, 60, 90, 180, 270, 365])
        axes.set_xlabel("Days since the first purchase")
        axes.set_ylabel("Share with a second purchase")
        percent_axis(axes, 0.85)
        axes.legend(frameon=False, loc="upper left", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_labels(results: dict[str, Any], output: Path) -> None:
    """How often the inactivity label is wrong, by the length of the window."""
    block = results["labels"]
    windows = block["windows"]
    title = "Churn labels set on 9 December 2010, checked against the following year"
    meta = FigureMetadata(
        figure_id="label-backtest",
        title=title,
        caption=(
            f"The {block['customers']} customers with a purchase before 9 December 2010, labelled "
            "churned if their last purchase was more than w days before that date. For each "
            "window w: the share of customers labelled churned who bought again within the next "
            "365 days, and the share labelled active who did not. " + SOURCE
        ),
        alt_text=(
            "Two lines against the window from 30 to 365 days. The share of churned labels that "
            f"were wrong falls from {windows[0]['churned_who_returned']:.0%} to "
            f"{windows[-1]['churned_who_returned']:.0%}. The share of active labels that were "
            f"wrong rises from {windows[0]['active_who_did_not_return']:.0%} to "
            f"{windows[-1]['active_who_did_not_return']:.0%}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        w = [row["window"] for row in windows]
        axes.plot(
            w,
            [row["churned_who_returned"] for row in windows],
            color=ORANGE,
            marker="o",
            markersize=4,
            linewidth=1.6,
            label="labelled churned, bought again",
        )
        axes.plot(
            w,
            [row["active_who_did_not_return"] for row in windows],
            color=BLUE,
            marker="s",
            markersize=4,
            linestyle="--",
            linewidth=1.6,
            label="labelled active, did not buy again",
        )
        for row in windows:
            axes.annotate(
                f"{row['labelled_churned_share']:.0%}",
                (row["window"], 0.02),
                ha="center",
                color=TEXT_SECONDARY,
                fontsize=profile.font_points - 2,
            )
        axes.text(
            w[0],
            0.075,
            "share labelled churned:",
            color=TEXT_SECONDARY,
            fontsize=profile.font_points - 2,
            ha="left",
        )
        axes.set_xticks(w)
        axes.set_xlabel("Days without a purchase before the label says churned (w)")
        axes.set_ylabel("Share of labels that were wrong")
        percent_axis(axes, 0.6)
        axes.legend(frameon=False, loc="upper right", fontsize=profile.font_points - 1)
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def figure_frequency(results: dict[str, Any], output: Path) -> None:
    """Time to the next purchase after the cutoff, by number of past purchase days."""
    bands = results["labels"]["frequency"]
    title = "Time to the next purchase after 9 December 2010, by past purchase days"
    names = []
    for band in bands:
        if band["from"] == band["to"]:
            names.append("1 purchase day")
        elif band["to"] > 1000:
            names.append(f"{band['from']} or more")
        else:
            names.append(f"{band['from']} to {band['to']}")
    meta = FigureMetadata(
        figure_id="return-by-frequency",
        title=title,
        caption=(
            "Share of customers with a purchase before 9 December 2010 who bought again within t "
            "days of that date, by the number of distinct days on which they had bought in the "
            "year before. Nobody is censored before 365 days, because the data run exactly 365 "
            "days past the cutoff. " + SOURCE
        ),
        alt_text=(
            "Four rising curves over 365 days. Customers with one past purchase day reach "
            f"{bands[0]['return_365']:.0%} after a year, those with ten or more "
            f"{bands[-1]['return_365']:.0%}, most of them within the first month."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        figure = new_figure(profile)
        axes = figure.subplots(1, 1)
        for band, name, colour in zip(bands, names, SEQUENTIAL, strict=True):
            curve = band["curve"]
            axes.plot(
                [p[0] for p in curve],
                [p[1] for p in curve],
                color=colour,
                linewidth=1.8,
                label=f"{name} (n = {band['n']:,})",
            )
            axes.text(
                368,
                curve[-1][1],
                f"{band['return_365']:.0%}",
                color=TEXT,
                fontsize=profile.font_points - 1,
                va="center",
            )
        axes.set_xlim(0, 395)
        axes.set_xticks([0, 30, 60, 90, 180, 270, 365])
        axes.set_xlabel("Days after 9 December 2010")
        axes.set_ylabel("Share who bought again")
        percent_axis(axes, 1.0)
        axes.legend(
            frameon=False,
            loc="lower right",
            fontsize=profile.font_points - 1,
            title="Past purchase days",
            title_fontsize=profile.font_points - 1,
        )
        chrome(axes, "y")
        return finish(figure, profile, title)

    export_pair(output, meta, draw, height_ratio=0.6)


def main(argv: Sequence[str] | None = None) -> int:
    """Write every figure into a new directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    args.output.mkdir(parents=False, exist_ok=False)
    figure_follow_up(results, args.output)
    figure_cohorts(results, args.output)
    figure_curve(results, args.output)
    figure_labels(results, args.output)
    figure_frequency(results, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
