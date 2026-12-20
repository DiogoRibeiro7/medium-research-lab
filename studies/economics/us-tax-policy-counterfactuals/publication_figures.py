"""Render publication pairs directly from the selected verified result tables."""

import csv
from importlib import import_module
from pathlib import Path
from typing import Any, cast

from medium_research.visualisation import (
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
)

Row = dict[str, str]
LABELS = {
    "mechanical": "Mechanical",
    "tax-stabilizers": "Tax + stabilizers",
    "debt-rate": "Debt-rate",
    "responsive": "Responsive",
}
COLORS = {
    "mechanical": "#63758A",
    "tax-stabilizers": "#087E8B",
    "debt-rate": "#3660A6",
    "responsive": "#B65B27",
}
SOURCE = (
    "OMB FY2027 historical tables; FRED/BEA/BLS 2026-12-12 snapshot; "
    "Romer and Romer narrative Table 1; Treasury OTA WP81; JCT JCX-1-13."
)


def rows(path: Path) -> list[Row]:
    """Read an already fingerprinted table."""
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def figure(profile: FigureProfile, title: str) -> Any:
    """Create a fresh headless, appropriately sized canvas."""
    module = import_module("matplotlib.figure")
    fig = module.Figure(figsize=(profile.width_inches, profile.height_inches), layout="constrained")
    if profile.show_title:
        fig.suptitle(title, fontweight="bold")
    return fig


def style_axis(ax: Any, *, vertical: bool = True) -> None:
    """Consistent unobtrusive axes for print and screen."""
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y" if vertical else "x", color="#DFE5EA", linewidth=0.6)
    ax.set_axisbelow(True)


def windows(ax: Any) -> None:
    """Mark the finite scored fiscal-year windows, without implying legal expiry."""
    for first, last in ((1982, 1985), (2013, 2022)):
        ax.axvspan(first - 0.5, last + 0.5, color="#DCE5ED", alpha=0.6, linewidth=0)


def render(tables: Path, destination: Path) -> None:
    """Generate five paired figures and metadata from the same publication tables."""
    annual = rows(tables / "annual-joint.csv")
    terminal = [r for r in rows(tables / "terminal.csv") if r["scenario"] == "joint-restricted"]
    lp = rows(tables / "m1-responses.csv")
    uncertainty = rows(tables / "joint-uncertainty.csv")
    destination.mkdir()

    def debt(profile: FigureProfile) -> ExportableFigure:
        fig = figure(profile, "Federal debt under two restricted tax-score reversals")
        axes = fig.subplots(2, 1, sharex=True)
        for ax, observed, counter, divisor, ylabel in (
            (axes[0], "observed_debt_usd_bn", "counterfactual_debt_usd_bn", 1000, "USD trillion"),
            (axes[1], "observed_debt_gdp_pct", "counterfactual_debt_gdp_pct", 1, "% of GDP"),
        ):
            windows(ax)
            style_axis(ax)
            base = [r for r in annual if r["closure"] == "mechanical"]
            ax.plot(
                [int(r["fiscal_year"]) for r in base],
                [float(r[observed]) / divisor for r in base],
                color="#242C35",
                linewidth=2.2,
                label="Observed",
            )
            for name in LABELS:
                series = [r for r in annual if r["closure"] == name]
                ax.plot(
                    [int(r["fiscal_year"]) for r in series],
                    [float(r[counter]) / divisor for r in series],
                    color=COLORS[name],
                    linewidth=1.6,
                    linestyle="--" if name == "mechanical" else "-",
                    label=LABELS[name],
                )
            ax.set_ylabel(ylabel)
            ax.set_xlim(1980, 2025)
            ax.set_ylim(bottom=0)
        axes[0].legend(loc="upper left", ncol=2, frameon=False)
        axes[1].set_xlabel("Fiscal year")
        return cast(ExportableFigure, fig)

    export_pair(
        destination,
        FigureMetadata(
            "debt-trajectories",
            "Federal debt under two restricted tax-score reversals",
            "Federal debt held by the public and debt/GDP, FY1980-2025. Shaded bands mark "
            "the two score windows. The curves are conditional paths, not full-policy estimates.",
            "Two stacked line charts show observed debt and four restricted counterfactual "
            "paths. All begin together in 1980. Counterfactual debt is lower by 2025.",
            SOURCE,
            "empirical",
        ),
        debt,
        height_ratio=0.95,
    )

    def responses(profile: FigureProfile) -> ExportableFigure:
        fig = figure(profile, "Historical responses to a 1%-of-GDP tax increase")
        axes = fig.subplots(2, 2, sharex=True)
        outcomes = (
            ("GDPC1", "Real GDP"),
            ("GPDIC1", "Private investment"),
            ("PCECC96", "Real consumption"),
            ("PAYEMS", "Payroll employment"),
        )
        for ax, (series, label) in zip(axes.flat, outcomes, strict=True):
            group = [r for r in lp if r["series"] == series]
            x = [int(r["horizon"]) for r in group]
            ax.fill_between(
                x,
                [float(r["bootstrap_lower"]) for r in group],
                [float(r["bootstrap_upper"]) for r in group],
                color="#BCDCE0",
                alpha=0.8,
                linewidth=0,
            )
            ax.plot(
                x,
                [float(r["effect"]) for r in group],
                color=COLORS["tax-stabilizers"],
                linewidth=1.8,
            )
            ax.axhline(0, color="#60676F", linewidth=0.8)
            style_axis(ax)
            ax.set_title(label, loc="left")
            ax.set_xticks([0, 4, 8, 12])
            ax.set_ylabel("Log %")
        for ax in axes[1]:
            ax.set_xlabel("Quarters after shock")
        return cast(ExportableFigure, fig)

    export_pair(
        destination,
        FigureMetadata(
            "historical-responses",
            "Historical responses to a 1%-of-GDP tax increase",
            "M1 baseline LP estimates and pointwise 2.5-97.5% circular-block bootstrap "
            "percentiles (400 draws, 16-quarter blocks). Revised-data reconstruction; "
            "common origins 1950Q1-2004Q4, outcomes through 2007Q4.",
            "Four panels show initially small and later negative estimated output, investment, "
            "consumption and employment responses. Shaded regions show conditional sampling "
            "variation.",
            SOURCE,
            "empirical",
        ),
        responses,
        height_ratio=0.8,
    )

    def macro(profile: FigureProfile) -> ExportableFigure:
        fig = figure(profile, "Economic feedback in the restricted joint experiment")
        axes = fig.subplots(2, 1, sharex=True)
        for ax, key, label in (
            (axes[0], "real_gdp_diff_pct", "Real GDP"),
            (axes[1], "real_investment_diff_pct", "Real investment"),
        ):
            windows(ax)
            style_axis(ax)
            ax.axhline(0, color="#60676F", linewidth=0.8, linestyle="--")
            for name in list(LABELS)[1:]:
                group = [r for r in annual if r["closure"] == name]
                ax.plot(
                    [int(r["fiscal_year"]) for r in group],
                    [float(r[key]) for r in group],
                    color=COLORS[name],
                    linewidth=1.7,
                    label=LABELS[name],
                )
            ax.set_title(label, loc="left")
            ax.set_ylabel("% vs observed")
            ax.set_xlim(1980, 2025)
        axes[0].legend(loc="upper right", frameon=False)
        axes[1].set_xlabel("Fiscal year")
        return cast(ExportableFigure, fig)

    export_pair(
        destination,
        FigureMetadata(
            "macro-feedback",
            "Economic feedback in the restricted joint experiment",
            "Real GDP and investment differences in the three dynamic closures. Large early "
            "swings and the rebound after the imposed ERTA score exit illustrate model risk.",
            "GDP and investment fall in the mid-1980s and rebound after the imposed score-window "
            "exit, with smaller subsequent differences. None of the paths is a causal prediction.",
            SOURCE,
            "empirical",
        ),
        macro,
        height_ratio=0.95,
    )

    def decomposition(profile: FigureProfile) -> ExportableFigure:
        fig = figure(profile, "Where the avoided debt comes from")
        ax = fig.subplots()
        parts = (
            ("cumulative_direct_usd_bn", "Direct receipts", "#395C88"),
            ("cumulative_tax_base_usd_bn", "Tax-base feedback", "#84B8BC"),
            ("cumulative_primary_saved_usd_bn", "Primary savings", "#D8AE60"),
            ("cumulative_interest_saved_usd_bn", "Interest savings", "#377D69"),
        )
        positive = [0.0] * len(terminal)
        negative = [0.0] * len(terminal)
        y = list(range(len(terminal)))
        for key, label, color in parts:
            v = [float(r[key]) / 1000 for r in terminal]
            offsets = [p if x >= 0 else n for x, p, n in zip(v, positive, negative, strict=True)]
            ax.barh(y, v, left=offsets, color=color, label=label, height=0.56)
            positive = [p + max(0, x) for p, x in zip(positive, v, strict=True)]
            negative = [n + min(0, x) for n, x in zip(negative, v, strict=True)]
        for i, r in enumerate(terminal):
            ax.text(
                positive[i] + 0.07, i, f"{float(r['debt_avoided_usd_bn']) / 1000:.2f}", va="center"
            )
        ax.set_yticks(y, [LABELS[r["closure"]] for r in terminal])
        ax.invert_yaxis()
        ax.set_xlim(min(0, min(negative)), max(positive) * 1.17)
        ax.set_xlabel("FY2025 cumulative avoided debt (USD trillion)")
        style_axis(ax, vertical=False)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=2, frameon=False)
        return cast(ExportableFigure, fig)

    export_pair(
        destination,
        FigureMetadata(
            "debt-decomposition",
            "Where the avoided debt comes from",
            "Accounting decomposition of joint restricted avoided debt. Interest savings "
            "dominate; direct receipt gains are identical across the four closures.",
            "Four stacked horizontal bars separate direct receipts, tax-base feedback, primary "
            "savings and interest savings. Interest is the largest component in each bar.",
            SOURCE,
            "empirical",
        ),
        decomposition,
        height_ratio=0.66,
    )

    def ranges(profile: FigureProfile) -> ExportableFigure:
        fig = figure(profile, "Sampling variation and assumption sensitivity")
        axes = fig.subplots(2, 1, sharex=True)
        y = list(range(len(uncertainty)))
        for ax, lo, hi, point, subtitle in (
            (
                axes[0],
                "bootstrap_p025_usd_bn",
                "bootstrap_p975_usd_bn",
                "bootstrap_p50_usd_bn",
                "Bootstrap: fixed assumptions",
            ),
            (
                axes[1],
                "scenario_min_usd_bn",
                "scenario_max_usd_bn",
                "reference_usd_bn",
                "Finite sensitivity grid: successful in-support cases",
            ),
        ):
            style_axis(ax, vertical=False)
            for i, r in enumerate(uncertainty):
                color = COLORS[r["closure"]]
                ax.hlines(i, float(r[lo]) / 1000, float(r[hi]) / 1000, color=color, linewidth=3)
                ax.scatter(
                    float(r[point]) / 1000,
                    i,
                    color=color,
                    s=25,
                    zorder=3,
                    edgecolor="white",
                    linewidth=0.5,
                )
            ax.set_yticks(y, [LABELS[r["closure"]] for r in uncertainty])
            ax.invert_yaxis()
            ax.set_title(subtitle, loc="left")
            ax.set_xlim(0, 10.5)
            ax.set_ylim(2.5, -0.5)
        axes[1].set_xlabel("FY2025 avoided debt (USD trillion)")
        return cast(ExportableFigure, fig)

    export_pair(
        destination,
        FigureMetadata(
            "uncertainty-ranges",
            "Sampling variation and assumption sensitivity",
            "Top: 16-quarter block bootstrap percentiles with fixed score paths and closure, "
            "point is median. Bottom: finite deterministic grid extrema, point is reference. "
            "Grid ranges are not confidence intervals and omit failed/out-of-support cases.",
            "On a common trillion-dollar axis, the sampling intervals are narrow while the "
            "successful scenario ranges span several trillions across all closures.",
            SOURCE,
            "empirical",
        ),
        ranges,
        height_ratio=0.82,
    )
