"""Productivity measured in prices: Portugal against the EU27, Spain, Italy, Germany and Poland.

Reproduces every number, table and figure of the chapter "Productivity Measured in Prices" of
the book A Balanced Economy for Portugal. Three descriptive questions:

1. How much of the growth of value added per hour from the start to the end year came from
   prices and how much from volumes? Nominal value added per hour = volume per hour x implicit
   price, exactly, by industry and for the whole economy (current prices, chain-linked volumes
   and hours worked by all workers).
2. How large is Portugal's gap in value added per hour in euros by industry, how much of it
   does the mix of industries explain, and how much the economy-wide price level?
3. What do Portugal's exports of bottled wine and leather footwear fetch per kg, against Italy,
   Spain and France, and how did those unit values move?

Accounting only, no estimation and no imputation. Chain-linked industry volumes are never summed
across industries. Unit values mix price and product mix and are reported as such. PyArrow reads
the verified Parquet inputs and UltraPlot draws the figures in the lab's house style.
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

SOURCE_ACCOUNTS = "Eurostat (nama_10_a64, nama_10_a64_e, prc_ppp_ind_1); author's calculations."
SOURCE_TRADE = "Eurostat Comext (DS-045409); author's calculations."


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
    current: dict[
        Key, float
    ]  # (nace, geo, year) -> gross value added, million euro, current prices
    volume: dict[
        Key, float
    ]  # (nace, geo, year) -> gross value added, chain-linked 2020 million euro
    hours: dict[Key, float]  # (nace, geo, year) -> hours worked by all workers, thousands
    gdp_ppp: dict[Key, float]  # (geo, year) -> purchasing power parity for GDP, euro per PPS
    trade: dict[Key, float]  # (reporter, partner, product, indicator, year) -> value


def load_data(tables: Mapping[str, Sequence[Row]]) -> Data:
    va = [r for r in tables["value_added"] if r["na_item"] == "B1G"]
    hours = [r for r in tables["hours"] if r["na_item"] == "EMP_DC" and r["unit"] == "THS_HW"]
    ppp = [
        r for r in tables["ppp"] if r["indic_ppp"] == "PPP_EU27_2020" and r["ppp_cat18"] == "GDP"
    ]
    exports = [r for r in tables["exports"] if str(r["flow"]) == "2"]
    return Data(
        current=index([r for r in va if r["unit"] == "CP_MEUR"], ("nace_r2", "geo", "time")),
        volume=index([r for r in va if r["unit"] == "CLV20_MEUR"], ("nace_r2", "geo", "time")),
        hours=index(hours, ("nace_r2", "geo", "time")),
        gdp_ppp=index(ppp, ("geo", "time")),
        trade=index(exports, ("reporter", "partner", "product", "indicators", "time")),
    )


# ---------------------------------------------------------------------------
# 1. Prices and volumes


def split(data: Data, nace: str, geo: str, start: int, end: int) -> dict[str, float] | None:
    """Growth of nominal value added per hour and its exact price and volume factors.

    nominal = volume x price, with volume = (Q1/H1)/(Q0/H0) and price = (V1/Q1)/(V0/Q0). The log
    shares add to one. Returns None when an input is missing.
    """
    a, b = str(start), str(end)
    try:
        v0, v1 = data.current[(nace, geo, a)], data.current[(nace, geo, b)]
        q0, q1 = data.volume[(nace, geo, a)], data.volume[(nace, geo, b)]
        h0, h1 = data.hours[(nace, geo, a)], data.hours[(nace, geo, b)]
    except KeyError:
        return None
    nominal = (v1 / h1) / (v0 / h0)
    volume = (q1 / h1) / (q0 / h0)
    price = (v1 / q1) / (v0 / q0)
    if not math.isclose(nominal, volume * price, rel_tol=1e-12):
        raise ValueError("price-volume identity failed")
    log_nominal = math.log(nominal)
    return {
        "nominal_growth_pct": 100.0 * (nominal - 1.0),
        "volume_growth_pct": 100.0 * (volume - 1.0),
        "price_growth_pct": 100.0 * (price - 1.0),
        "price_share_of_log_growth": math.log(price) / log_nominal if log_nominal else float("nan"),
    }


# ---------------------------------------------------------------------------
# 2. The gap in value added per hour


def per_hour(data: Data, nace: str, geo: str, year: int) -> float:
    """Value added per hour worked in euro, current prices."""
    return data.current[(nace, geo, str(year))] * 1e6 / (data.hours[(nace, geo, str(year))] * 1e3)


def gap(data: Data, focus: str, eu: str, year: int, industries: Sequence[str]) -> dict[str, Any]:
    """The focus country's value added per hour against the aggregate.

    Actual, at the aggregate's mix of hours across industries, and in purchasing power standards
    with the GDP parity.
    """
    total_focus, total_eu = per_hour(data, "TOTAL", focus, year), per_hour(data, "TOTAL", eu, year)
    eu_hours = data.hours[("TOTAL", eu, str(year))]
    focus_hours = data.hours[("TOTAL", focus, str(year))]
    rows, at_eu_mix, covered = [], 0.0, 0.0
    for nace in industries:
        try:
            own, other = per_hour(data, nace, focus, year), per_hour(data, nace, eu, year)
        except (KeyError, ZeroDivisionError):
            continue
        weight = data.hours[(nace, eu, str(year))] / eu_hours
        at_eu_mix += own * weight
        covered += weight
        rows.append(
            {
                "nace_r2": nace,
                "focus_eur_per_hour": own,
                "eu_eur_per_hour": other,
                "ratio_pct": 100.0 * own / other,
                "focus_hours_share_pct": 100.0 * data.hours[(nace, focus, str(year))] / focus_hours,
                "eu_hours_share_pct": 100.0 * weight,
            }
        )
    if not math.isclose(covered, 1.0, abs_tol=0.01):
        raise ValueError(f"industries cover {covered:.3f} of the aggregate's hours")
    ppp = data.gdp_ppp[(focus, str(year))] / data.gdp_ppp[(eu, str(year))]
    return {
        "year": year,
        "focus_eur_per_hour": total_focus,
        "eu_eur_per_hour": total_eu,
        "ratio_pct": 100.0 * total_focus / total_eu,
        "ratio_at_eu_industry_mix_pct": 100.0 * at_eu_mix / total_eu,
        "ratio_in_pps_pct": 100.0 * total_focus / ppp / total_eu,
        "gdp_price_level_pct": 100.0 * ppp,
        "industries": rows,
    }


# ---------------------------------------------------------------------------
# 3. Export unit values


def unit_value(data: Data, reporter: str, partner: str, product: str, year: int) -> float | None:
    """Euro per kg: value over net mass (reported in 100 kg)."""
    y = str(year)
    value = data.trade.get((reporter, partner, product, "VALUE_IN_EUROS", y))
    mass = data.trade.get((reporter, partner, product, "QUANTITY_IN_100KG", y))
    if value is None or not mass:
        return None
    return value / (mass * 100.0)


def run(config: Mapping[str, Any], data: Data) -> dict[str, Any]:
    focus, eu = str(config["focus"]), str(config["aggregate"])
    geos = [focus, *config["comparators"], eu]
    start, end = int(config["start_year"]), int(config["end_year"])
    industries = list(config["industries"])
    trade = config["trade"]

    splits = []
    for geo in geos:
        for nace in ["TOTAL", *industries]:
            result = split(data, nace, geo, start, end)
            if result is not None:
                splits.append({"geo": geo, "nace_r2": nace, "start": start, "end": end, **result})

    gaps = gap(data, focus, eu, end, industries)

    values = []
    first, last, provisional = (
        int(trade["first_year"]),
        int(trade["last_year"]),
        int(trade["provisional_year"]),
    )
    for product in trade["products"]:
        for partner in trade["partners"]:
            for reporter in trade["reporters"]:
                for year in range(first, provisional + 1):
                    uv = unit_value(data, reporter, partner, product, year)
                    if uv is not None:
                        values.append(
                            {
                                "product": product,
                                "partner": partner,
                                "reporter": reporter,
                                "year": year,
                                "eur_per_kg": uv,
                                "provisional": year > last,
                            }
                        )
    lookup = {
        (r["product"], r["partner"], r["reporter"], r["year"]): r["eur_per_kg"] for r in values
    }
    partner, bench = str(trade["partner"]), str(trade["benchmark"])
    summary: dict[str, Any] = {}
    for product in trade["products"]:
        rows = {}
        for reporter in trade["reporters"]:
            a, b = (
                lookup.get((product, partner, reporter, first)),
                lookup.get((product, partner, reporter, last)),
            )
            if a is None or b is None:
                continue
            rows[reporter] = {
                f"eur_per_kg_{first}": a,
                f"eur_per_kg_{last}": b,
                "growth_pct": 100.0 * (b / a - 1.0),
                f"relative_to_{bench}_{last}_pct": 100.0
                * b
                / lookup[(product, partner, bench, last)],
            }
        y = str(last)
        mass = data.trade[(focus, partner, product, "QUANTITY_IN_100KG", y)] * 100.0
        actual = data.trade[(focus, partner, product, "VALUE_IN_EUROS", y)]
        at_bench = mass * lookup[(product, partner, bench, last)]
        summary[product] = {
            "label": trade["products"][product],
            "reporters": rows,
            "focus_exports_eur": actual,
            "focus_net_mass_kg": mass,
            f"focus_exports_at_{bench}_unit_value_eur": at_bench,
            "difference_eur": at_bench - actual,
        }

    return {
        "period": [start, end],
        "price_volume": splits,
        "gap": gaps,
        "export_unit_values": values,
        "export_summary": summary,
        "trade_window": {
            "first_year": first,
            "last_year": last,
            "provisional_year": provisional,
            "note": trade["note"],
        },
    }


# ---------------------------------------------------------------------------
# Figures


NACE_LABELS = {
    "A": "Agriculture, forestry, fishing",
    "C": "Manufacturing",
    "F": "Construction",
    "G": "Trade",
    "I": "Accommodation, food",
    "J": "Information, communication",
    "M": "Professional, scientific",
    "N": "Administrative, support",
    "Q": "Health, social work",
    "TOTAL": "Whole economy",
}
GEO_LABELS = {
    "PT": "Portugal",
    "ES": "Spain",
    "IT": "Italy",
    "DE": "Germany",
    "PL": "Poland",
    "FR": "France",
    "EU27_2020": "EU27",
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
    trade = config["trade"]
    colours = dict(zip(trade["reporters"], HOUSE_PALETTE, strict=False))
    values = cast(list[Mapping[str, Any]], results["export_unit_values"])

    meta = FigureMetadata(
        figure_id="export-unit-values",
        title="What wine and shoe exports fetch per kg",
        caption=(
            "Export unit values (euro per kg) of bottled wine (HS 220421) and leather footwear "
            "(HS 6403) to all countries, Portugal, Italy, Spain and France, 2010-2025. 2025 is "
            "provisional (open markers). Unit values mix price and product mix. Net masses break "
            "before 2010, so earlier years are not shown."
        ),
        alt_text=(
            "Two line charts. For bottled wine, France rises from about 4 to about 8 euro per kg, "
            "Italy from about 2.5 to about 4.5, Portugal from about 2.9 to about 3.4 and Spain "
            "from about 1.8 to about 2.9. For leather shoes, France and Italy rise from about 45 "
            "to about 100 euro per kg, while Portugal rises from about 29 to about 40 and Spain "
            "stays between about 35 and 47."
        ),
        source=SOURCE_TRADE,
        data_kind="empirical",
    )

    def draw_trade(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2)
        for ax, (product, label) in zip(axes, trade["products"].items(), strict=True):
            for reporter in trade["reporters"]:
                rows = sorted(
                    (
                        r
                        for r in values
                        if r["product"] == product
                        and r["reporter"] == reporter
                        and r["partner"] == trade["partner"]
                    ),
                    key=lambda r: r["year"],
                )
                firm = [r for r in rows if not r["provisional"]]
                late = [r for r in rows if r["provisional"]]
                ax.plot(
                    [r["year"] for r in firm],
                    [r["eur_per_kg"] for r in firm],
                    color=colours[reporter],
                    lw=1.6 if reporter == "PT" else 1.1,
                    label=GEO_LABELS[reporter],
                )
                if late and firm:
                    ax.plot(
                        [firm[-1]["year"], late[0]["year"]],
                        [firm[-1]["eur_per_kg"], late[0]["eur_per_kg"]],
                        color=colours[reporter],
                        lw=0.8,
                        ls=":",
                    )
                    ax.scatter(
                        [late[0]["year"]],
                        [late[0]["eur_per_kg"]],
                        s=14,
                        facecolor="white",
                        edgecolor=colours[reporter],
                        zorder=5,
                    )
            ax.set_title(label)
            ax.set_ylabel("Euro per kg")
            ax.set_ylim(0, None)
            house_axes(ax)
        figure.legend(axes[0].get_legend_handles_labels()[0], loc="b", ncols=4, frame=False)
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_trade, height_ratio=0.5, backend="ultraplot")

    start, end = results["period"]
    totals = [r for r in results["price_volume"] if r["nace_r2"] == "TOTAL"]
    order = [config["focus"], *config["comparators"], config["aggregate"]]
    totals = sorted(totals, key=lambda r: order.index(r["geo"]))
    meta = FigureMetadata(
        figure_id="price-volume-split",
        title="Growth of value added per hour: volume and price",
        caption=(
            f"Growth of value added per hour worked at current prices, {start}-{end}, split "
            f"exactly into the growth of volume per hour (chain-linked 2020 prices) and of the "
            f"implicit price of value added, whole economy. Log points, so the two parts add up "
            f"to the total."
        ),
        alt_text=(
            "Horizontal stacked bars for Portugal, Spain, Italy, Germany, Poland and the EU27, "
            "each split into a volume part and a price part. Prices account for most of the "
            "growth in every country except Poland, where volume and price contribute about "
            "equally."
        ),
        source=SOURCE_ACCOUNTS,
        data_kind="empirical",
    )

    def draw_split(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        ys = list(range(len(totals)))[::-1]
        vol = [100.0 * math.log(1 + r["volume_growth_pct"] / 100.0) for r in totals]
        pri = [100.0 * math.log(1 + r["price_growth_pct"] / 100.0) for r in totals]
        ax.barh(ys, vol, color=HOUSE_PALETTE[0], height=0.6, label="Volume per hour")
        ax.barh(ys, pri, left=vol, color=HOUSE_PALETTE[1], height=0.6, label="Price")
        ax.set_yticks(ys, [GEO_LABELS[r["geo"]] for r in totals])
        ax.set_xlabel(f"Log points, {start}-{end}")
        ax.axvline(0, color=HOUSE_TEXT_SECONDARY, lw=0.7)
        house_axes(ax, grid="x")
        ax.legend(loc="lr", ncols=1, frame=False)
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_split, height_ratio=0.55, backend="ultraplot")

    gaps = results["gap"]
    rows = [r for r in gaps["industries"] if r["nace_r2"] in config["highlight_industries"]]
    rows = sorted(rows, key=lambda r: r["ratio_pct"])
    meta = FigureMetadata(
        figure_id="industry-gap",
        title=f"Portugal's value added per hour against the EU27, {gaps['year']}",
        caption=(
            f"Value added per hour worked at current prices in Portugal as a percentage of the "
            f"EU27, by industry, {gaps['year']}, euro without price-level adjustment. The dotted "
            f"line is the whole economy. Industry price levels are not available, so the ratios "
            f"mix differences in prices and in volumes."
        ),
        alt_text=(
            "Dot plot of nine industries. Portugal's value added per hour is about 37 to 82 per "
            "cent of the EU27 level: lowest in administrative and support services, below 50 in "
            "manufacturing, construction and professional services, highest in agriculture and in "
            "accommodation and food. The whole economy is at about 54 per cent."
        ),
        source=SOURCE_ACCOUNTS,
        data_kind="empirical",
    )

    def draw_gap(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        ys = list(range(len(rows)))
        ax.scatter([r["ratio_pct"] for r in rows], ys, s=28, color=HOUSE_PALETTE[0], zorder=5)
        for y, r in zip(ys, rows, strict=True):
            ax.plot([0, r["ratio_pct"]], [y, y], color=HOUSE_TEXT_SECONDARY, lw=0.6)
        ax.axvline(gaps["ratio_pct"], color=HOUSE_PALETTE[1], lw=1.0, ls=":")
        ax.set_yticks(ys, [NACE_LABELS[r["nace_r2"]] for r in rows])
        ax.set_xlim(0, 100)
        ax.set_xlabel("Portugal as % of EU27, euro per hour")
        house_axes(ax, grid="x")
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_gap, height_ratio=0.6, backend="ultraplot")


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
    summary = {k: v for k, v in results.items() if k not in ("price_volume", "export_unit_values")}
    summary["price_volume_total"] = [r for r in results["price_volume"] if r["nace_r2"] == "TOTAL"]
    (output / "results" / "results.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    write_csv(output / "results" / "price_volume_split.csv", results["price_volume"])
    write_csv(output / "results" / "industry_gap_2024.csv", results["gap"]["industries"])
    write_csv(output / "results" / "export_unit_values.csv", results["export_unit_values"])
    if draw is not None:
        draw(output, results, config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
