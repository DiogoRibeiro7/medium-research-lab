"""Original publication figures from deterministic statutory scenario tables.

All quantitative marks read the serialized run outputs, not a second tax
calculation. The only derived benchmark is the no-tax real return.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Sequence
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import cast

from matplotlib.axes import Axes

from medium_research.visualisation import (
    HOUSE_PALETTE,
    HOUSE_TEXT,
    HOUSE_TEXT_SECONDARY,
    ExportableFigure,
    FigureMetadata,
    FigureProfile,
    export_pair,
    house_axes,
    house_figure,
    house_title,
)

D = Decimal
Row = dict[str, str]
BLUE, ORANGE, TEAL, GOLD, PINK, _GREEN = HOUSE_PALETTE
SOURCE = "Original statutory scenarios; Portugal mainland, 2026; sources.md and config.json."

METADATA = (
    FigureMetadata(
        figure_id="follow-the-money",
        title="Follow the money, not the label",
        caption=(
            "Three hypothetical EUR 100 cash transactions. An existing share purchase "
            "transfers ownership without directly financing the issuer. A new issue "
            "provides financing but need not fund new fixed capital. A company's purchase "
            "of newly produced equipment is gross fixed capital formation; it does not "
            "guarantee an immediate rise in output or productivity. Financial markets "
            "can nevertheless influence investment indirectly through liquidity, "
            "valuation and financing conditions."
        ),
        alt_text=(
            "Three cash-flow diagrams. Existing equity: buyer pays seller, issuer "
            "receives nothing. New equity: investor pays issuer, which receives funding. "
            "New equipment: firm pays supplier and acquires productive fixed capital."
        ),
        source="Conceptual illustration based on ESA 2010, chapters 3 and 5.",
        data_kind="theoretical",
    ),
    FigureMetadata(
        figure_id="personal-tax-rates",
        title="The personal tax comparison depends on income and holding time",
        caption=(
            "Panel A compares average wage IRS alone and IRS plus employee social "
            "contributions with separate securities-gain IRS at 365 days and eight "
            "years (qualifying securities). Panel B isolates compulsory aggregation "
            "for a 364-day holding when taxable income including the gain reaches "
            "EUR 86,634, assuming no other income. The curves are computed on the "
            "declared income grid, with the aggregation discontinuity shown separately. "
            "Denominators are gross annual wages or net realised gains before the "
            "holding exclusion. The wage case includes the modelled general-expense "
            "credit, not employer contributions. Not observed or final settlement rates."
        ),
        alt_text=(
            "Two line charts across annual wages or net gains up to EUR 300,000. "
            "Wage IRS rises with income; adding employee contributions raises the "
            "wage burden. Separate gains at 365 days and eight years remain flat. "
            "The 364-day gain schedule jumps at the compulsory aggregation threshold."
        ),
        source=SOURCE + " personal_tax.csv.",
        data_kind="theoretical",
    ),
    FigureMetadata(
        figure_id="integrated-burden",
        title="A common resource denominator changes the comparison",
        caption=(
            "Each pair starts with an equal employer cost or domestic pre-IRC profit. "
            "Labour: general payroll regime and salary-only IRS with the modelled "
            "general-expense credit. Profit: 19% national IRC and immediate full "
            "distribution subject to separate 28% dividend IRS, excluding surtaxes. "
            "Bars partition the common resource; labels show net personal shares. "
            "This is an accounting illustration, not economic incidence. Social "
            "contributions finance entitlements that are not valued here."
        ),
        alt_text=(
            "Six stacked bars compare labour with distributed profit at EUR 30,000, "
            "100,000 and 250,000. Each bar sums to 100%, dividing net personal income, "
            "employee and employer contributions, personal IRS and corporate IRC."
        ),
        source=SOURCE + " integrated_burden.csv.",
        data_kind="theoretical",
    ),
    FigureMetadata(
        figure_id="timing-and-inflation",
        title="Real returns at a hypothetical 5% nominal return",
        caption=(
            "Hypothetical 5% nominal annual return and EUR 100,000 initial principal. "
            "Panel A varies the horizon at 2% annual inflation; panel B varies "
            "inflation at eight years. Annual and deferred flat 28% taxation isolate "
            "timing. The two relief scenarios successively apply qualifying holding "
            "exclusions and, only for eligible shares, Article 50 acquisition-basis "
            "coefficients for 2026 disposals. Assumed inflation is not statutory "
            "indexation. Dots mark evaluated scenarios; lines guide the eye. "
            "No historical or forecast returns and no universal ETF eligibility."
        ),
        alt_text=(
            "Two line charts of annualised real net return. The first varies holding "
            "periods at 2% inflation, comparing five tax assumptions including no tax. "
            "The second holds the horizon at eight years and shows how higher "
            "inflation reduces real returns, potentially below zero."
        ),
        source=SOURCE + " timing_inflation.csv; no-tax reference from (1+r)/(1+i)-1.",
        data_kind="theoretical",
    ),
)


def _rows(path: Path) -> list[Row]:
    """Read the actual serialized scenario table."""
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _one(rows: Sequence[Row], **criteria: str | Decimal) -> Row:
    """Reject missing or ambiguous scenario selections."""
    matches = [
        row for row in rows
        if all(
            (D(row[key]) == value if row[key] else False)
            if isinstance(value, Decimal) else row[key] == value
            for key, value in criteria.items()
        )
    ]
    if len(matches) != 1:
        raise ValueError(f"expected one scenario for {criteria}, found {len(matches)}")
    return matches[0]


def _cash_flow(profile: FigureProfile) -> ExportableFigure:
    """Draw the three accounting transactions on the same visual scale."""
    figure, axes = house_figure(profile, nrows=3)
    transactions = (
        ("A  Existing share", "Buyer", "Existing owner",
         "Issuer cash: unchanged\nNo new fixed capital", BLUE),
        ("B  New share issue", "Investor", "Issuing company",
         "Issuer cash: +€100\nFinancing, not yet fixed investment", TEAL),
        ("C  Newly produced equipment", "Company", "Supplier",
         "Company acquires €100 of equipment\nGross fixed capital formation", ORANGE),
    )
    for ax, (title, sender, receiver, consequence, color) in zip(
        axes, transactions, strict=True
    ):
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_axis_off()
        ax.text(0.01, 0.94, title, weight="bold", va="top")
        for x, label in ((0.18, sender), (0.82, receiver)):
            ax.text(
                x, 0.61, label, ha="center", va="center",
                bbox={"boxstyle": "round,pad=0.45", "fc": "#f2f5f8",
                      "ec": color, "lw": 1.0},
            )
        ax.annotate(
            "", xy=(0.60, 0.61), xytext=(0.40, 0.61),
            arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.7},
        )
        ax.text(0.5, 0.75, "€100 cash", color=HOUSE_TEXT, ha="center")
        ax.text(0.5, 0.29, consequence, ha="center", va="center",
                color=HOUSE_TEXT_SECONDARY)
    return cast(ExportableFigure, house_title(figure, profile, METADATA[0].title))


def _personal(profile: FigureProfile, rows: Sequence[Row]) -> ExportableFigure:
    """Compare personal average rates, separating short-term aggregation."""
    figure, axes = house_figure(profile, nrows=2)
    a, b = axes
    styles = (
        ("wage_credit", "irs_effective_rate", "Wage: IRS", BLUE, "-"),
        ("wage_credit", "personal_burden_rate", "Wage: IRS + employee SSC", BLUE, "--"),
        ("gain_365d", "irs_effective_rate", "Gain: 365 days", ORANGE, "-"),
        ("gain_8y", "irs_effective_rate", "Gain: 8 years (eligible)", TEAL, "-"),
    )
    for case, field, label, color, linestyle in styles:
        selected = sorted(
            (r for r in rows if r["case_id"] == case), key=lambda r: D(r["amount_eur"])
        )
        if not selected:
            raise ValueError(f"missing series: {case}")
        a.plot(
            [float(D(r["amount_eur"]) / 1000) for r in selected],
            [float(D(r[field]) * 100) for r in selected],
            color=color, linestyle=linestyle, label=label,
        )
    a.set_title("A  Personal burden", loc="left")
    a.legend(loc="upper left", frameon=False, ncol=1)
    short = sorted(
        (r for r in rows if r["case_id"] == "gain_364d"),
        key=lambda r: D(r["amount_eur"]),
    )
    long = sorted(
        (r for r in rows if r["case_id"] == "gain_365d"),
        key=lambda r: D(r["amount_eur"]),
    )
    if not short or not long:
        raise ValueError("missing short or long holding series")
    b.plot(
        [float(D(r["amount_eur"]) / 1000) for r in long],
        [float(D(r["irs_effective_rate"]) * 100) for r in long],
        color=ORANGE, label="365 days", lw=2,
    )
    for aggregated in ("False", "True"):
        segment = [r for r in short if r["mandatory_aggregation"] == aggregated]
        if not segment:
            raise ValueError("missing aggregation regime")
        b.plot(
            [float(D(r["amount_eur"]) / 1000) for r in segment],
            [float(D(r["irs_effective_rate"]) * 100) for r in segment],
            color=BLUE, linestyle="--", label="364 days" if aggregated == "False" else None,
            lw=1.5,
        )
    first = next(r for r in short if r["mandatory_aggregation"] == "True")
    threshold = float(D(first["amount_eur"]) / 1000)
    b.axvline(threshold, ymax=0.88, color=HOUSE_TEXT_SECONDARY, linestyle=":", lw=1)
    b.text(threshold + 5, 6, f"€{int(D(first['amount_eur'])):,}\nthreshold",
           color=HOUSE_TEXT_SECONDARY, va="bottom")
    b.set_title("B  Short holding: compulsory aggregation", loc="left")
    b.legend(loc="upper left", frameon=False)
    for ax in (a, b):
        ax.set_xlim(0, 305)
        ax.set_xticks([0, 50, 100, 150, 200, 250, 300])
        ax.set_ylim(0, 65)
        ax.set_yticks([0, 10, 20, 30, 40, 50, 60])
        ax.set_ylabel("Average burden (%)")
        house_axes(ax)
    a.set_xlabel("Annual gross wage or net realised gain (€ thousands)")
    b.set_xlabel("Net realised gain (€ thousands)")
    return cast(ExportableFigure, house_title(figure, profile, METADATA[1].title))


def _integrated(profile: FigureProfile, rows: Sequence[Row]) -> ExportableFigure:
    """Partition each matched resource amount into taxes, SSC and net."""
    figure, ax = house_figure(profile)
    amounts = (D(30000), D(100000), D(250000))
    chosen = [
        row
        for amount in amounts
        for row in (
            _one(rows, resource_eur=amount, case_id="labour_cost"),
            _one(rows, resource_eur=amount, case_id="distributed_profit",
                 corporate_rate=D("0.19")),
        )
    ]
    positions = [0, 1, 2.5, 3.5, 5, 6]
    components = (
        ("net_personal_income_eur", "Net personal income", BLUE),
        ("personal_irs_eur", "Personal IRS", ORANGE),
        ("employee_ssc_eur", "Employee SSC", TEAL),
        ("employer_ssc_eur", "Employer SSC", GOLD),
        ("corporate_tax_eur", "Corporate IRC", PINK),
    )
    bottom = [0.0] * len(chosen)
    for key, label, color in components:
        values = [float(100 * D(r[key]) / D(r["resource_eur"])) for r in chosen]
        # Use absolute data-unit widths; UltraPlot otherwise scales width by local spacing.
        Axes.bar(ax, positions, values, bottom=bottom, color=color, label=label,
                 width=0.78, edgecolor="white", linewidth=0.5)
        if key == "net_personal_income_eur":
            for x, value in zip(positions, values, strict=True):
                ax.text(x, value / 2, f"{value:.1f}%", ha="center", va="center",
                        color="white", weight="bold")
        bottom = [old + value for old, value in zip(bottom, values, strict=True)]
    if not all(abs(value - 100) < 1e-8 for value in bottom):
        raise ValueError("integrated components do not partition resource")
    ax.set_xticks(positions, ["Labour", "Profit"] * len(amounts))
    for midpoint, amount in zip((0.5, 3, 5.5), amounts, strict=True):
        ax.text(midpoint, -0.07, f"€{amount / 1000:.0f}k", ha="center",
                va="top", transform=ax.get_xaxis_transform(), weight="bold")
    ax.set_ylim(0, 125)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Share of common resource (%)")
    ax.legend(loc="upper center", ncol=2, frameon=False)
    house_axes(ax)
    return cast(ExportableFigure, house_title(figure, profile, METADATA[2].title))


def _timing(profile: FigureProfile, rows: Sequence[Row]) -> ExportableFigure:
    """Compare annualised real net outcomes at fixed nominal return."""
    figure, axes = house_figure(profile, nrows=2)
    styles = (
        ("annual_flat", "Annual flat 28%", ORANGE, "-", "o"),
        ("deferred_flat", "Deferred flat 28%", GOLD, "--", "s"),
        ("deferred_relief_nominal_basis", "Deferred + holding relief", BLUE, "-", "^"),
        ("deferred_relief_article50_2026", "Relief + eligible basis correction", TEAL, "--", "d"),
    )
    for ax, field, fixed, title, xlabel in (
        (axes[0], "years", {"annual_inflation": D("0.02")},
         "A  Different horizons · 2% inflation", "Holding period (years)"),
        (axes[1], "annual_inflation", {"years": D(8)},
         "B  Different inflation rates · 8 years", "Annual inflation (%)"),
    ):
        subset = [
            r for r in rows if D(r["annual_nominal_return"]) == D("0.05")
            and all(D(r[k]) == v for k, v in fixed.items())
        ]
        x_values = sorted({D(r[field]) for r in subset})
        if not x_values:
            raise ValueError("missing timing scenarios")
        multiplier = 100 if field == "annual_inflation" else 1
        x = [float(value * multiplier) for value in x_values]
        for case, label, color, linestyle, marker in styles:
            selected = [_one(subset, case_id=case, **{field: val}) for val in x_values]
            ax.plot(
                x, [float(D(r["annualised_real_net_return"]) * 100) for r in selected],
                color=color, linestyle=linestyle, marker=marker, markersize=3,
                label=label, lw=1.5,
            )
        no_tax = [
            float(100 * (D("1.05") / (1 + (
                val if field == "annual_inflation" else fixed["annual_inflation"]
            )) - 1))
            for val in x_values
        ]
        ax.plot(x, no_tax, color=HOUSE_TEXT_SECONDARY, linestyle=":", label="No tax", lw=1.5)
        ax.axhline(0, color=HOUSE_TEXT_SECONDARY, lw=0.8)
        ax.set_title(title, loc="left")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Real net return (% / year)")
        ax.set_xticks(x)
        ax.set_ylim((-0.15, 3.6) if field == "years" else (-3.5, 6.3))
        house_axes(ax)
    axes[1].legend(loc="upper right", ncol=1, frameon=False)
    return cast(ExportableFigure, house_title(figure, profile, METADATA[3].title))


def export_figures(output_dir: Path) -> None:
    """Export all four figure pairs with scientific metadata."""
    figure_dir = output_dir / "figures"
    figure_dir.mkdir()
    draws: tuple[Callable[[FigureProfile], ExportableFigure], ...] = (
        _cash_flow,
        partial(_personal, rows=_rows(output_dir / "personal_tax.csv")),
        partial(_integrated, rows=_rows(output_dir / "integrated_burden.csv")),
        partial(_timing, rows=_rows(output_dir / "timing_inflation.csv")),
    )
    for metadata, draw, height_ratio in zip(
        METADATA, draws, (0.78, 1.12, 0.83, 1.14), strict=True
    ):
        export_pair(figure_dir, metadata, draw, height_ratio=height_ratio, backend="ultraplot")
