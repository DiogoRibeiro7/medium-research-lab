"""Generate Medium PNG and print PDF figures from verified aggregate results."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from medium_research.visualisation import FigureMetadata, FigureProfile, export_pair

SOURCE = (
    "US Census Bureau, Annual Survey of State Government Finances and Population Estimates; "
    "World Bank WDI (consumer prices, IMF International Financial Statistics); own calculations."
)
BLUE = "#257de0"
ORANGE = "#f47230"
GREEN = "#008a17"
MUTED = "#666666"


def canvas(profile: FigureProfile) -> Any:
    """Headless figure using the shared publication profiles."""
    module = import_module("matplotlib.figure")
    return module.Figure(
        figsize=(profile.width_inches, profile.height_inches), layout="constrained"
    )


def chrome(ax: Any, axis: str = "y") -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color("#888888")
    ax.grid(axis=axis, color="#e6e6e6")
    ax.set_axisbelow(True)


def title(fig: Any, profile: FigureProfile, text: str) -> None:
    if profile.show_title:
        fig.suptitle(text, fontweight="bold", x=0.02, ha="left")


def fiscal_scale(result: dict[str, Any], out: Path) -> None:
    """Show national fiscal amounts in constant 2024 dollars."""
    rows = result["national"]
    heading = "US state lottery sales and fiscal retention, 2012\u20132024"
    meta = FigureMetadata(
        figure_id="real-fiscal-scale",
        title=heading,
        caption=(
            "Fiscal years; calendar-year US CPI converted all amounts to 2024 dollars. "
            "Gross retention is ticket sales less prizes; proceeds are the separate published "
            "amount after administration. " + SOURCE
        ),
        alt_text=(
            "Four lines from 2012 to 2024: real ticket sales, prizes, gross retention and "
            "published proceeds. Ticket sales reached $104.7 billion in 2024; "
            "gross retention was $34.5 billion."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        fig = canvas(profile)
        ax = fig.subplots()
        for key, name, colour, style in (
            ("sales", "Ticket sales", BLUE, "-"),
            ("prizes", "Prizes", "#777777", "--"),
            ("retention", "Gross retention", ORANGE, "-"),
            ("proceeds", "Published proceeds", GREEN, "-"),
        ):
            ax.plot(
                [r["year"] for r in rows],
                [r[f"{key}_2024_usd"] / 1e9 for r in rows],
                label=name, color=colour, linestyle=style, linewidth=1.8,
                marker="o", markersize=2.7,
            )
        ax.set_ylabel("Billions of 2024 USD")
        ax.set_ylim(bottom=0)
        ax.set_xticks(range(2012, 2025, 2))
        ax.legend(loc="upper left", frameon=False, ncol=2)
        chrome(ax)
        title(fig, profile, heading)
        return fig

    export_pair(out, meta, draw, height_ratio=0.65)


def per_resident(result: dict[str, Any], out: Path) -> None:
    """Do not join the two Census population vintages with a line."""
    rows = result["national"]
    heading = "Gross retention per resident, adjusted for inflation"
    meta = FigureMetadata(
        figure_id="real-retention-per-resident",
        title=heading,
        caption=(
            "Gross retention divided by July 1 population, including all 50 states, or only "
            "states reporting positive ticket sales that year. Lines break at the change "
            "from Census Vintage 2020 to Vintage 2025. All amounts are in 2024 dollars, "
            "not observed losses of an average resident. " + SOURCE
        ),
        alt_text=(
            "Two pairs of separated lines for 2012\u20132019 and 2020\u20132024. "
            "The positive-sales states denominator gives a slightly higher ratio than "
            "all 50 states. "
            "The 2024 ratios are $106 and $102 respectively."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        fig = canvas(profile)
        ax = fig.subplots()
        for vintage in (2020, 2025):
            segment = [r for r in rows if r["population_vintage"] == vintage]
            for key, label, colour in (
                ("retention_2024_usd_per_resident", "All 50 states", BLUE),
                ("positive_sales_retention_2024_usd_per_resident",
                 "States with positive sales", ORANGE),
            ):
                ax.plot(
                    [r["year"] for r in segment], [r[key] for r in segment],
                    color=colour, label=label if vintage == 2020 else None,
                    marker="o", markersize=3, linewidth=1.8,
                )
        ax.axvspan(2019.4, 2019.6, color="#dddddd", alpha=0.6)
        ax.set_ylabel("2024 USD per resident")
        ax.set_ylim(bottom=0)
        ax.set_xticks(range(2012, 2025, 2))
        ax.legend(frameon=False, loc="lower right")
        chrome(ax)
        title(fig, profile, heading)
        return fig

    export_pair(out, meta, draw, height_ratio=0.6)


def states(result: dict[str, Any], out: Path) -> None:
    """Plot the two tails among positive-sales states, not a population ranking."""
    active = sorted(
        (r for r in result["states_2024"] if r["positive_sales"]),
        key=lambda r: (r["retention_usd_per_resident"], r["state"]),
    )
    selected = active[:5] + active[-5:]
    national = result["national"][-1]["retention_2024_usd_per_resident"]
    heading = "The geographic variation in lottery retention in FY2024"
    meta = FigureMetadata(
        figure_id="state-retention-2024",
        title=heading,
        caption=(
            "Five lowest and five highest positive-sales states by reported sales less "
            "prizes divided by state population. Dashed line: all-50-state ratio of totals. "
            "Five zero-sales states are excluded from the displayed tails, not from the "
            "national denominator. Full table contains every state. Different lottery games, "
            "nonresident purchases and reporting practices may influence comparisons. "
            + SOURCE
        ),
        alt_text=(
            "Horizontal bars of the five lowest and five highest positive-sales states. "
            f"{active[-1]['state']} has the largest ratio, "
            f"${active[-1]['retention_usd_per_resident']:.0f} per resident; "
            f"{active[0]['state']} the smallest, "
            f"${active[0]['retention_usd_per_resident']:.0f}. "
            f"The national ratio is ${national:.0f}."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw(profile: FigureProfile) -> Any:
        fig = canvas(profile)
        ax = fig.subplots()
        positions = [0, 1, 2, 3, 4, 6, 7, 8, 9, 10]
        values = [r["retention_usd_per_resident"] for r in selected]
        ax.barh(positions, values, height=0.65, color=[BLUE] * 5 + [ORANGE] * 5)
        ax.set_yticks(positions, [r["state"] for r in selected])
        ax.axvline(national, color=MUTED, linestyle="--", label="50-state ratio")
        ax.set_xlim(0, max(values) * 1.17)
        ax.set_xlabel("Reported gross retention (USD per resident)")
        for position, value in zip(positions, values, strict=True):
            ax.text(value + 4, position, f"${value:.0f}", va="center")
        ax.legend(frameon=False, loc="lower right")
        chrome(ax, "x")
        title(fig, profile, heading)
        return fig

    export_pair(out, meta, draw, height_ratio=0.85)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    result = json.loads(args.results.read_text(encoding="utf-8"))
    pins = json.loads(Path(__file__).with_name("inputs.json").read_text(encoding="utf-8"))
    if result.get("input_pins") != pins:
        raise ValueError("Results do not match the study's pinned input contract")
    args.output.mkdir(parents=True, exist_ok=False)
    fiscal_scale(result, args.output)
    per_resident(result, args.output)
    states(result, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
