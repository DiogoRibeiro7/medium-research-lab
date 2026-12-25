"""Profit margins and returns on capital: Portuguese food retail, Europe and Jeronimo Martins.

Reproduces every number, table and figure of the chapter "Profit Margins and Returns on Capital"
of the book A Balanced Economy for Portugal. Three descriptive questions:

1. What share of turnover and of value added do supermarkets, retail, food wholesale, food
   manufacturing and the business economy keep as gross operating surplus, in Portugal, Spain,
   France, Italy, Germany, Poland and the EU27 (Eurostat structural business statistics)?
2. In the audited segment accounts of Jeronimo Martins, how does the operating margin on sales of
   Pingo Doce and Recheio compare with operating profit on the net assets the segments tie up,
   and how does the identity return = margin x turnover of net assets split the difference?
3. How much of the group's business do suppliers and other operating creditors finance, and how
   much of its profit is paid out as dividends?

Accounting only, no estimation and no imputation. Rates are computed from published levels; gaps
stay gaps. Company figures are as printed in the annual reports (EUR million) and are management
measures where the reports say so. PyArrow reads the verified Parquet inputs and UltraPlot draws
the figures in the lab's house style.
"""

import argparse
import csv
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, cast

Row = Mapping[str, Any]
Key = tuple[str, ...]

SOURCE_SBS = "Eurostat (sbs_ovw_act, sbs_na_dt_r2); author's calculations."
SOURCE_JM = "Jeronimo Martins SGPS, annual reports 2023 and 2025; author's calculations."
DAYS = 365.0


def read_inputs(report_path: Path) -> tuple[dict[str, list[Row]], dict[str, Any]]:
    """Read every pinned table from the runner's verified offline report (selected columns only)."""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    parquet = import_module("pyarrow.parquet")
    tables: dict[str, list[Row]] = {}
    provenance: dict[str, Any] = {"contract_sha256": report["contract_sha256"]}
    for alias in sorted(datasets):
        entry = datasets[alias]
        tables[alias] = parquet.read_table(
            entry["path"], columns=list(entry["selected_columns"])
        ).to_pylist()
        provenance[alias] = {
            key: entry[key] for key in ("dataset_id", "catalog_sha256", "parquet_sha256")
        }
    return tables, provenance


def index(rows: Sequence[Row], keys: Sequence[str]) -> dict[Key, float]:
    """Map each key tuple to its value, refusing duplicates. Rows without a value are skipped."""
    out: dict[Key, float] = {}
    for row in rows:
        if row["value"] is None:
            continue
        key = tuple(str(row[k]) for k in keys)
        if key in out:
            raise ValueError(f"duplicate observation {key}")
        out[key] = float(row["value"])
    return out


@dataclass(frozen=True, slots=True)
class Data:
    sbs: dict[Key, float]  # (nace, indicator, geo, year) -> value, 2021 onward
    sbs_old: dict[Key, float]  # (nace, indicator, geo, year) -> value, 2008-2020
    accounts: dict[Key, float]  # (segment, item, year) -> value as printed


def load_data(tables: Mapping[str, Sequence[Row]]) -> Data:
    jm = [r for r in tables["accounts"] if r["entity"] == "Jeronimo Martins SGPS"]
    return Data(
        sbs=index(tables["sbs"], ("nace_r2", "indic_sbs", "geo", "time")),
        sbs_old=index(tables["sbs_old"], ("nace_r2", "indic_sb", "geo", "time")),
        accounts=index(jm, ("segment", "item", "year")),
    )


def ratio(numerator: float | None, denominator: float | None, scale: float = 100.0) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return scale * numerator / denominator


# ---------------------------------------------------------------------------
# 1. Sector margins


def sector_rates(data: Data, nace: str, geo: str, year: int) -> dict[str, Any] | None:
    """Operating surplus over turnover and over value added, from published levels."""
    get = data.sbs.get
    y = str(year)
    turnover = get((nace, "NETTUR_MEUR", geo, y))
    surplus = get((nace, "GOS_MEUR", geo, y))
    value_added = get((nace, "AV_MEUR", geo, y))
    if surplus is None or (turnover is None and value_added is None):
        return None
    return {
        "nace_r2": nace,
        "geo": geo,
        "year": year,
        "turnover_meur": turnover,
        "value_added_meur": value_added,
        "surplus_meur": surplus,
        "surplus_pct_turnover": ratio(surplus, turnover),
        "surplus_pct_value_added": ratio(surplus, value_added),
        "personnel_pct_value_added": ratio(get((nace, "EXPN_SAL_BEN_MEUR", geo, y)), value_added),
        "resale_margin_pct_turnover": ratio(get((nace, "GM_GD_RS_MEUR", geo, y)), turnover),
        "published_rate_pct": get((nace, "GOR_PC", geo, y)),
    }


def old_rate(data: Data, nace: str, geo: str, year: int) -> float | None:
    """Gross operating surplus over turnover in the 2008-2020 table (V12170 / V12110)."""
    y = str(year)
    return ratio(
        data.sbs_old.get((nace, "V12170", geo, y)), data.sbs_old.get((nace, "V12110", geo, y))
    )


# ---------------------------------------------------------------------------
# 2. Segment margins and returns


def segment_returns(data: Data, segment: str, years: Sequence[int]) -> list[dict[str, Any]]:
    """Operating margin on sales, net assets and operating profit on net assets.

    Net assets = segment assets - segment liabilities at year end. Average net assets use the
    previous year end when it is available. return = margin x turnover holds exactly on the
    same capital base.
    """
    acc = data.accounts
    out = []
    for year in years:
        y = str(year)
        sales = acc[(segment, "net_sales_services", y)]
        external = acc.get((segment, "external_customers", y))
        ebit = acc[(segment, "ebit", y)]
        ebitda = acc[(segment, "ebitda", y)]
        assets = acc[(segment, "total_assets", y)]
        liabilities = acc[(segment, "total_liabilities", y)]
        net = assets - liabilities
        prev = str(year - 1)
        if (segment, "total_assets", prev) in acc:
            average = (
                net
                + acc[(segment, "total_assets", prev)]
                - acc[(segment, "total_liabilities", prev)]
            ) / 2.0
        else:
            average = None
        margin = 100.0 * ebit / sales
        turnover = sales / average if average else None
        on_average = 100.0 * ebit / average if average else None
        if (
            on_average is not None
            and turnover is not None
            and not math.isclose(on_average, margin * turnover, rel_tol=1e-12)
        ):
            raise ValueError("margin x turnover identity failed")
        out.append(
            {
                "segment": segment,
                "year": year,
                "net_sales_meur": sales,
                "external_sales_meur": external,
                "ebitda_meur": ebitda,
                "ebit_meur": ebit,
                "total_assets_meur": assets,
                "total_liabilities_meur": liabilities,
                "net_assets_meur": net,
                "average_net_assets_meur": average,
                "ebitda_margin_pct": 100.0 * ebitda / sales,
                "ebit_margin_pct": margin,
                "liabilities_pct_assets": 100.0 * liabilities / assets,
                "ebit_pct_year_end_net_assets": 100.0 * ebit / net,
                "ebit_pct_average_net_assets": on_average,
                "sales_to_average_net_assets": turnover,
                "ebit_pct_total_assets": 100.0 * ebit / assets,
            }
        )
    return out


# ---------------------------------------------------------------------------
# 3. Group: returns, supplier finance and dividends


def group_view(data: Data, years: Sequence[int], shares_year: int) -> dict[str, Any]:
    acc = data.accounts
    g = "Group"
    rows: list[dict[str, Any]] = []
    paid: dict[int, float] = {}
    for year in years:
        y, prev = str(year), str(year - 1)
        sales = acc[(g, "net_sales_services", y)]
        income = acc[(g, "net_income_attributable", y)]
        equity = acc[(g, "equity_attributable", y)]
        invested = acc[(g, "invested_capital", y)]
        working = acc[(g, "total_working_capital", y)]
        ebit = acc[(g, "ebit", y)]
        eq_avg = (
            (equity + acc[(g, "equity_attributable", prev)]) / 2.0
            if (g, "equity_attributable", prev) in acc
            else None
        )
        ic_avg = (
            (invested + acc[(g, "invested_capital", prev)]) / 2.0
            if (g, "invested_capital", prev) in acc
            else None
        )
        shares = acc[(g, "shares_total", y)] - acc[(g, "own_shares", y)]
        paid[year] = acc[(g, "dividend_per_share", y)] * shares / 1e6
        rows.append(
            {
                "year": year,
                "net_sales_meur": sales,
                "ebit_meur": ebit,
                "net_income_attributable_meur": income,
                "equity_attributable_meur": equity,
                "invested_capital_meur": invested,
                "total_working_capital_meur": working,
                "net_margin_pct": 100.0 * income / sales,
                "ebit_margin_pct": 100.0 * ebit / sales,
                "return_on_average_equity_pct": 100.0 * income / eq_avg if eq_avg else None,
                "ebit_pct_average_invested_capital": 100.0 * ebit / ic_avg if ic_avg else None,
                "working_capital_pct_sales": 100.0 * working / sales,
                "working_capital_days_of_sales": DAYS * working / sales,
                "dividends_paid_meur": paid[year],
            }
        )
    stated = acc.get((g, "dividends_paid", str(shares_year)))
    if stated is not None and abs(paid[shares_year] - stated) > 1.0:
        raise ValueError("dividend per share x shares disagrees with the stated distribution")
    first, last = years[0], years[-1]
    credit = {}
    for year in (last - 1, last):
        y = str(year)
        cost = acc[(g, "net_sales_services", y)] - acc[(g, "gross_margin", y)]
        inventories = acc[(g, "inventories", y)]
        creditors = acc[(g, "trade_creditors_current", y)]
        credit[str(year)] = {
            "cost_of_sales_meur": cost,
            "inventories_meur": inventories,
            "trade_creditors_meur": creditors,
            "inventory_days": DAYS * inventories / cost,
            "creditor_days": DAYS * creditors / cost,
            "creditors_to_inventories": creditors / inventories,
        }
    income_total = sum(acc[(g, "net_income_attributable", str(y))] for y in years)
    paid_total = sum(paid.values())
    return {
        "years": rows,
        "supplier_credit": credit,
        "dividends": {
            "period": [first, last],
            "paid_meur": paid_total,
            "net_income_attributable_meur": income_total,
            "paid_pct_income": 100.0 * paid_total / income_total,
        },
    }


def segment_shares(data: Data, year: int, segments: Sequence[str]) -> dict[str, Any]:
    """Each segment's share of the group's net sales (total) and EBIT."""
    acc = data.accounts
    y = str(year)
    total_sales, total_ebit = acc[("Total", "net_sales_services", y)], acc[("Total", "ebit", y)]
    return {
        s: {
            "net_sales_pct": 100.0 * acc[(s, "net_sales_services", y)] / total_sales,
            "ebit_pct": 100.0 * acc[(s, "ebit", y)] / total_ebit,
        }
        for s in segments
    }


# ---------------------------------------------------------------------------
# Run


def run(config: Mapping[str, Any], data: Data) -> dict[str, Any]:
    geos = [str(config["focus"]), *config["comparators"], str(config["aggregate"])]
    year = int(config["comparison_year"])
    sector = []
    for nace in config["activities"]:
        for geo in geos:
            for y in range(int(config["first_year"]), int(config["last_year"]) + 1):
                r = sector_rates(data, nace, geo, y)
                if r is not None:
                    sector.append(r)
    comparison = [r for r in sector if r["year"] == year]
    focus = str(config["focus"])
    food = str(config["food_retail"])
    series = [
        {
            "geo": focus,
            "nace_r2": food,
            "year": y,
            "table": "sbs_na_dt_r2",
            "surplus_pct_turnover": v,
        }
        for y in range(int(config["old_first_year"]), int(config["old_last_year"]) + 1)
        if (v := old_rate(data, food, focus, y)) is not None
    ] + [
        {
            "geo": focus,
            "nace_r2": food,
            "year": r["year"],
            "table": "sbs_ovw_act",
            "surplus_pct_turnover": r["surplus_pct_turnover"],
        }
        for r in sector
        if r["geo"] == focus and r["nace_r2"] == food
    ]
    seg_years = list(range(int(config["segment_first_year"]), int(config["segment_last_year"]) + 1))
    segments = [row for s in config["segments"] for row in segment_returns(data, s, seg_years)]
    group_years = list(range(int(config["group_first_year"]), int(config["group_last_year"]) + 1))
    group = group_view(data, group_years, int(config["group_last_year"]))
    shares = segment_shares(
        data, int(config["segment_last_year"]), [*config["segments"], config["largest_segment"]]
    )
    return {
        "comparison_year": year,
        "sector_comparison": comparison,
        "sector_rates": sector,
        "food_retail_series": series,
        "segments": segments,
        "group": group,
        "segment_shares": shares,
    }


# ---------------------------------------------------------------------------
# Figures

GEO_LABELS = {
    "PT": "Portugal",
    "ES": "Spain",
    "FR": "France",
    "IT": "Italy",
    "DE": "Germany",
    "PL": "Poland",
    "EU27_2020": "EU27",
}
SEGMENT_LABELS = {
    "Portugal Retail (Pingo Doce)": "Pingo Doce",
    "Portugal Cash & Carry (Recheio)": "Recheio",
}


def draw_figures(output: Path, results: Mapping[str, Any], config: Mapping[str, Any]) -> None:
    from medium_research.visualisation import (
        HOUSE_PALETTE,
        HOUSE_TEXT_SECONDARY,
        FigureMetadata,
        FigureProfile,
        export_pair,
        house_axes,
        house_figure,
        house_title,
    )

    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    year = results["comparison_year"]
    food, total = str(config["food_retail"]), str(config["business_economy"])
    order = [str(config["focus"]), *config["comparators"], str(config["aggregate"])]
    comp = {(r["nace_r2"], r["geo"]): r for r in results["sector_comparison"]}
    geos = [g for g in order if (food, g) in comp and (total, g) in comp]

    meta = FigureMetadata(
        figure_id="operating-rates",
        title=f"Supermarkets keep a small share of what they sell, {year}",
        caption=(
            f"Gross operating surplus as a percentage of turnover, {year}: retail sale in "
            f"non-specialised stores with food predominating (NACE G4711, supermarkets and "
            f"hypermarkets) and the total business economy. Surplus is value added minus personnel "
            f"costs, before depreciation, interest, rents and tax."
        ),
        alt_text=(
            "Dot plot of seven areas. Supermarkets keep between about 2.7 per cent of turnover "
            "(France) and 7.8 per cent (Poland) as gross operating surplus, with Portugal at about "
            "3.3 and the EU27 at about 4.4. The whole business economy keeps between about 8.6 and "
            "14.3 per cent, Portugal about 12.9."
        ),
        source=SOURCE_SBS,
        data_kind="empirical",
    )

    def draw_rates(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        ys = list(range(len(geos)))[::-1]
        a = [comp[(food, g)]["surplus_pct_turnover"] for g in geos]
        b = [comp[(total, g)]["surplus_pct_turnover"] for g in geos]
        for y, lo, hi in zip(ys, a, b, strict=True):
            ax.plot([lo, hi], [y, y], color=HOUSE_TEXT_SECONDARY, lw=0.6)
        ax.scatter(a, ys, s=30, color=HOUSE_PALETTE[0], zorder=5, label="Supermarkets (G4711)")
        ax.scatter(b, ys, s=30, color=HOUSE_PALETTE[1], zorder=5, label="Business economy")
        ax.set_yticks(ys, [GEO_LABELS[g] for g in geos])
        ax.set_xlim(0, None)
        ax.set_ylim(-1.4, len(geos) - 0.5)
        ax.set_xlabel("Gross operating surplus, % of turnover")
        house_axes(ax, grid="x")
        ax.legend(loc="lr", ncols=2, frame=False)
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_rates, height_ratio=0.6, backend="ultraplot")

    seg_rows = [r for r in results["segments"] if r["ebit_pct_average_net_assets"] is not None]
    years = sorted({r["year"] for r in seg_rows})
    meta = FigureMetadata(
        figure_id="margin-and-return",
        title="Thin margins on sales, high returns on net assets",
        caption=(
            f"Operating profit (EBIT) of Jeronimo Martins' two Portuguese segments as a percentage "
            f"of net sales and of average net assets (segment assets minus segment liabilities), "
            f"{years[0]}-{years[-1]}. Note the different scales. Segment liabilities include "
            f"trade creditors and leases as allocated by the company."
        ),
        alt_text=(
            "Two bar charts. Pingo Doce earns an operating profit of about 1.6 to 1.9 per cent of "
            "its sales and about 18 to 20 per cent of its average net assets each year. "
            "Recheio earns about 3.2 to 3.7 per cent of sales and about 195 to 235 per cent of its "
            "small average net assets."
        ),
        source=SOURCE_JM,
        data_kind="empirical",
    )

    def draw_returns(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2)
        width = 0.38
        for ax, segment in zip(axes, config["segments"], strict=True):
            rows = sorted((r for r in seg_rows if r["segment"] == segment), key=lambda r: r["year"])
            xs = list(range(len(rows)))
            ax.bar(
                [x - width / 2 for x in xs],
                [r["ebit_margin_pct"] for r in rows],
                width=width,
                color=HOUSE_PALETTE[0],
                label="On net sales",
            )
            ax.bar(
                [x + width / 2 for x in xs],
                [r["ebit_pct_average_net_assets"] for r in rows],
                width=width,
                color=HOUSE_PALETTE[1],
                label="On average net assets",
            )
            peak = max(r["ebit_pct_average_net_assets"] for r in rows)
            step = 5 if peak <= 40 else 50
            top = step * math.ceil(1.25 * peak / step)
            ax.set_ylim(0, top)
            ax.set_yticks(list(range(0, top + 1, step)))
            ax.set_xticks(xs, [str(r["year"]) for r in rows])
            ax.set_title(SEGMENT_LABELS[segment])
            ax.set_ylabel("EBIT, %")
            house_axes(ax, grid="y")
        axes[0].legend(loc="ul", ncols=1, frame=False)
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_returns, height_ratio=0.5, backend="ultraplot")

    group_rows = cast(list[Mapping[str, Any]], results["group"]["years"])
    meta = FigureMetadata(
        figure_id="supplier-finance",
        title="Operating creditors finance the business",
        caption=(
            f"Jeronimo Martins group, total working capital in days of net sales, "
            f"{group_rows[0]['year']}-{group_rows[-1]['year']}. Negative: operating liabilities, "
            f"mainly amounts owed to suppliers, exceed inventories and receivables. Total working "
            f"capital is the company's management measure; the group is mostly Biedronka in Poland."
        ),
        alt_text=(
            "Bar chart of five years, all below zero. The group's total working capital is "
            "between about minus 44 and minus 58 days of net sales, that is, operating creditors "
            "fund about one and a half to two months of sales."
        ),
        source=SOURCE_JM,
        data_kind="empirical",
    )

    def draw_credit(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        xs = [r["year"] for r in group_rows]
        ax.bar(
            xs,
            [r["working_capital_days_of_sales"] for r in group_rows],
            width=0.6,
            color=HOUSE_PALETTE[0],
        )
        ax.axhline(0, color=HOUSE_TEXT_SECONDARY, lw=0.7)
        ax.set_xticks(xs, [str(x) for x in xs])
        ax.set_ylabel("Days of net sales")
        house_axes(ax, grid="y")
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_credit, height_ratio=0.55, backend="ultraplot")


# ---------------------------------------------------------------------------
# Entry point


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: (f"{v:.6f}" if isinstance(v, float) else v) for k, v in row.items()}
            )


def main(
    argv: Sequence[str] | None = None,
    *,
    draw: Callable[[Path, Mapping[str, Any], Mapping[str, Any]], None] | None = draw_figures,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True, help="runner's verified SDK report")
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    tables, provenance = read_inputs(args.inputs)
    results = run(config, load_data(tables))
    results["inputs"] = provenance
    output: Path = args.output_dir
    (output / "results").mkdir(parents=True, exist_ok=True)
    summary = {k: v for k, v in results.items() if k != "sector_rates"}
    (output / "results" / "results.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    write_csv(output / "results" / "sector_rates.csv", results["sector_rates"])
    write_csv(output / "results" / "segment_returns.csv", results["segments"])
    write_csv(output / "results" / "group_years.csv", results["group"]["years"])
    if draw is not None:
        draw(output, results, config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
