"""Production, national income, consumption and household income: Portugal, Ireland and the EU27.

Reproduces every number, table and figure of the chapter "GDP per Capita, National Income and
Household Consumption" of the book A Balanced Economy for Portugal. The analysis reads five
Eurostat tables curated by the data platform, resolved offline from the pinned article-data
contract by the experiment runner, and two published constants recorded with their sources in
config.json: Portugal's revised 2025 average population (Eurostat demo_gind, registered in the
data registry) and Ireland's 2025 modified gross national income (CSO).

Every computation is descriptive accounting: ratios of published aggregates, purchasing power
conversions and a recalculation per head with another population. Nothing is estimated or
imputed. Only the standard library is used for the numbers; PyArrow reads the verified Parquet
inputs and UltraPlot draws the figures in the lab's house style.
"""

import argparse
import csv
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, cast

Row = Mapping[str, Any]
Key = tuple[str, ...]

SOURCE = (
    "Eurostat (nama_10_gdp, nama_10_pe, prc_ppp_ind_1, nasa_10_nf_tr, ilc_di03, demo_gind), "
    "Central Statistics Office (Ireland); author's calculations."
)


# ---------------------------------------------------------------------------
# Inputs


def read_inputs(report_path: Path) -> tuple[dict[str, list[Row]], dict[str, Any]]:
    """Read every pinned table from the runner's verified offline report.

    The runner resolves the article-data contract through the platform SDK, which verifies
    the catalogue and Parquet SHA-256 of each table before this script starts. Only the
    selected columns are read. The returned provenance holds public identifiers only.
    """
    report = json.loads(report_path.read_text(encoding="utf-8"))
    datasets = cast(Mapping[str, Mapping[str, Any]], report["datasets"])
    parquet = import_module("pyarrow.parquet")
    tables: dict[str, list[Row]] = {}
    provenance: dict[str, Any] = {"contract_sha256": report["contract_sha256"]}
    for alias in sorted(datasets):
        entry = datasets[alias]
        columns = list(entry["selected_columns"])
        tables[alias] = parquet.read_table(entry["path"], columns=columns).to_pylist()
        provenance[alias] = {
            key: entry[key] for key in ("dataset_id", "catalog_sha256", "parquet_sha256")
        }
    return tables, provenance


def index(rows: Sequence[Row], keys: Sequence[str]) -> dict[Key, float]:
    """Map each key tuple to its value, refusing duplicates. Rows without a value are skipped."""
    out: dict[Key, float] = {}
    for row in rows:
        value = row["value"]
        if value is None:
            continue
        key = tuple(str(row[k]) for k in keys)
        if key in out:
            raise ValueError(f"duplicate observation {key}")
        out[key] = float(value)
    return out


@dataclass(frozen=True, slots=True)
class Data:
    gdp: dict[Key, float]  # (na_item, geo, year) -> million euro, current prices
    population: dict[Key, float]  # (geo, year) -> persons
    ppp: dict[Key, float]  # (indic_ppp, ppp_cat18, geo, year) -> value
    sectors: dict[Key, float]  # (direct, na_item, sector, geo, year) -> million euro
    silc: dict[Key, float]  # (statinfo, unit, geo, year) -> value


def load_data(tables: Mapping[str, Sequence[Row]]) -> Data:
    """Select the units and categories the chapter uses and check that each is unique."""
    gdp_rows = [r for r in tables["gdp"] if r["unit"] == "CP_MEUR"]
    pop_rows = [
        r for r in tables["population"] if r["unit"] == "THS_PER" and r["na_item"] == "POP_NC"
    ]
    sector_rows = [r for r in tables["sectors"] if r["unit"] == "CP_MEUR"]
    silc_rows = [r for r in tables["silc"] if r["age"] == "TOTAL" and r["sex"] == "T"]
    population = {k: v * 1000.0 for k, v in index(pop_rows, ("geo", "time")).items()}
    return Data(
        gdp=index(gdp_rows, ("na_item", "geo", "time")),
        population=population,
        ppp=index(tables["ppp"], ("indic_ppp", "ppp_cat18", "geo", "time")),
        sectors=index(sector_rows, ("direct", "na_item", "sector", "geo", "time")),
        silc=index(silc_rows, ("statinfo", "unit", "geo", "time")),
    )


# ---------------------------------------------------------------------------
# Measures


def per_head_index(
    data: Data,
    geo: str,
    aggregate: str,
    year: int,
    item: str,
    ppp_cat: str,
    population: float | None = None,
) -> float:
    """Volume per head in PPS as a percentage of the aggregate: (X / PPP / N) / (X_EU / N_EU)."""
    y = str(year)
    head = population if population is not None else data.population[(geo, y)]
    own = data.gdp[(item, geo, y)] / data.ppp[("PPP_EU27_2020", ppp_cat, geo, y)] / head
    eu = data.gdp[(item, aggregate, y)] / data.population[(aggregate, y)]
    return 100.0 * own / eu


def net(data: Data, item: str, geo: str, year: int, sector: str = "S1") -> float:
    """Received minus paid for one transaction of one sector."""
    y = str(year)
    return (
        data.sectors[("RECV", item, sector, geo, y)] - data.sectors[("PAID", item, sector, geo, y)]
    )


def balance(data: Data, item: str, geo: str, year: int, sector: str = "S1") -> float:
    """A balancing item (B5G, B6G), published with the same value on both sides."""
    y = str(year)
    received = data.sectors[("RECV", item, sector, geo, y)]
    if data.sectors.get(("PAID", item, sector, geo, y), received) != received:
        raise ValueError(f"{item} {geo} {y}: paid and received differ")
    return received


def run(config: Mapping[str, Any], data: Data) -> dict[str, Any]:
    countries = list(config["countries"])
    eu = str(config["aggregate"])
    ref = int(config["reference_year"])
    years = range(int(config["first_year"]), int(config["last_year"]) + 1)
    revised = config["revised_population"]
    star = config["ireland_gni_star"]

    # Indices per head, every year with complete inputs.
    series: list[dict[str, Any]] = []
    for year in years:
        for geo in countries:
            try:
                g = per_head_index(data, geo, eu, year, "B1GQ", "GDP")
                a = per_head_index(data, geo, eu, year, "P41", "A01")
            except KeyError:
                continue
            series.append({"year": year, "geo": geo, "gdp_per_head": g, "aic_per_head": a})

    # Population revision, holding the national-accounts aggregates fixed.
    pt, y = str(revised["geo"]), int(revised["year"])
    old = data.population[(pt, str(y))]
    new = float(revised["persons"])
    ratio = old / new

    # National income per head against the EU27's gross national income per head.
    eu_gni_head = balance(data, "B5G", eu, ref) / data.population[(eu, str(ref))]

    def gni_index(geo: str, gni: float, population: float | None = None) -> float:
        head = population if population is not None else data.population[(geo, str(ref))]
        return 100.0 * gni / data.ppp[("PPP_EU27_2020", "GDP", geo, str(ref))] / head / eu_gni_head

    silc = {
        (stat, geo): 100.0
        * data.silc[(stat, "PPS", geo, str(ref))]
        / data.silc[(stat, "PPS", eu, str(ref))]
        for stat in ("MEAN_EI", "MED_EI")
        for geo in countries
    }
    current = {(r["geo"]): r for r in series if r["year"] == ref}
    measures = [
        {
            "measure": "GDP per head",
            "PT_official": current["PT"]["gdp_per_head"],
            "PT_revised_population": per_head_index(data, pt, eu, ref, "B1GQ", "GDP", new),
            "IE": current["IE"]["gdp_per_head"],
        },
        {
            "measure": "National income per head",
            "PT_official": gni_index("PT", balance(data, "B5G", "PT", ref)),
            "PT_revised_population": gni_index("PT", balance(data, "B5G", "PT", ref), new),
            "IE": gni_index("IE", float(star["eur_million"])),
        },
        {
            "measure": "Actual individual consumption per head",
            "PT_official": current["PT"]["aic_per_head"],
            "PT_revised_population": per_head_index(data, pt, eu, ref, "P41", "A01", new),
            "IE": current["IE"]["aic_per_head"],
        },
        {
            "measure": "Mean equivalised household income",
            "PT_official": silc[("MEAN_EI", "PT")],
            "PT_revised_population": None,
            "IE": silc[("MEAN_EI", "IE")],
        },
        {
            "measure": "Median equivalised household income",
            "PT_official": silc[("MED_EI", "PT")],
            "PT_revised_population": None,
            "IE": silc[("MED_EI", "IE")],
        },
    ]

    # Portugal's primary income flows with the rest of the world.
    gdp_pt = data.gdp[("B1GQ", "PT", str(ref))]
    flows = [
        ("Gross domestic product", gdp_pt),
        ("Gross national income", balance(data, "B5G", "PT", ref)),
        ("Net compensation of employees", net(data, "D1", "PT", ref)),
        ("Net property income", net(data, "D4", "PT", ref)),
        ("Net distributed income of corporations", net(data, "D42", "PT", ref)),
    ]
    primary = [{"flow": name, "eur_million": v, "pct_gdp": 100.0 * v / gdp_pt} for name, v in flows]
    d42 = {}
    for year in years:
        try:
            d42[year] = net(data, "D42", "PT", year)
        except KeyError:
            continue
    largest = min(d42, key=lambda k: d42[k])

    # Household income as a share of GDP.
    households = []
    for geo in [*countries, eu]:
        for year in config["household_years"]:
            b = data.gdp[("B1GQ", geo, str(year))]
            households.append(
                {
                    "geo": geo,
                    "year": int(year),
                    "compensation_pct_gdp": 100.0
                    * data.sectors[("RECV", "D1", "S14_S15", geo, str(year))]
                    / b,
                    "disposable_income_pct_gdp": 100.0
                    * balance(data, "B6G", geo, int(year), "S14_S15")
                    / b,
                }
            )

    pt_series = [r for r in series if r["geo"] == "PT"]
    peak = max(pt_series, key=lambda r: r["aic_per_head"])
    trough = min((r for r in pt_series if r["year"] >= 2008), key=lambda r: r["aic_per_head"])
    results: dict[str, Any] = {
        "reference_year": ref,
        "ppp": {
            geo: {cat: data.ppp[("PPP_EU27_2020", cat, geo, str(ref))] for cat in ("GDP", "A01")}
            for geo in countries
        },
        "published_volume_index": {
            geo: {
                cat: data.ppp.get(("VI_PPS_EU27_2020_HAB", cat, geo, str(ref)))
                for cat in ("GDP", "A01")
            }
            for geo in countries
        },
        "population_revision": {
            "national_accounts_persons": old,
            "revised_persons": new,
            "increase_pct": 100.0 * (new / old - 1.0),
            "per_head_factor": ratio,
        },
        "measures": measures,
        "primary_income_pt": primary,
        "dividends_net_pt": {
            "largest_outflow_year": largest,
            "largest_outflow_eur_million": d42[largest],
            "first_year": min(d42),
            "last_year": max(d42),
        },
        "household_shares": households,
        "pt_consumption": {
            "2000": next(r["aic_per_head"] for r in pt_series if r["year"] == 2000),
            "peak_year": peak["year"],
            "peak": peak["aic_per_head"],
            "trough_year": trough["year"],
            "trough": trough["aic_per_head"],
        },
        "silc_pps": {
            f"{stat}_{geo}": data.silc[(stat, "PPS", geo, str(ref))]
            for stat in ("MEAN_EI", "MED_EI")
            for geo in [*countries, eu]
        },
        "pt_median_share_of_eu_by_survey": {
            str(year): 100.0
            * data.silc[("MED_EI", "PPS", "PT", str(year))]
            / data.silc[("MED_EI", "PPS", eu, str(year))]
            for year in years
            if ("MED_EI", "PPS", "PT", str(year)) in data.silc
            and ("MED_EI", "PPS", eu, str(year)) in data.silc
        },
        "series": series,
    }
    return results


# ---------------------------------------------------------------------------
# Figures


def draw_figures(output: Path, results: Mapping[str, Any]) -> None:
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
    series = cast(list[Mapping[str, Any]], results["series"])
    revised = {m["measure"]: m["PT_revised_population"] for m in results["measures"]}
    blue, orange = HOUSE_PALETTE[0], HOUSE_PALETTE[1]

    meta = FigureMetadata(
        figure_id="gdp-vs-consumption",
        title="Production and consumption per head, Ireland and Portugal",
        caption=(
            "Gross domestic product per head and actual individual consumption per head in "
            "purchasing power standards, Ireland and Portugal, 1995-2025, EU27 = 100. The hollow "
            "markers show Portugal's 2025 values with the revised resident population, holding "
            "the national accounts aggregates unchanged (circle: GDP, square: consumption)."
        ),
        alt_text=(
            "Two line charts. In Ireland GDP per head rises from about 100 to about 220 per cent "
            "of the EU average while consumption per head stays close to 95. In Portugal both "
            "lines stay between about 74 and 92, and the revised-population markers for 2025 sit "
            "about four to five points lower."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_lines(profile: FigureProfile) -> Any:
        figure, axes = house_figure(profile, 1, 2)
        for ax, geo, name in zip(axes, ("IE", "PT"), ("Ireland", "Portugal"), strict=True):
            rows = sorted((r for r in series if r["geo"] == geo), key=lambda r: r["year"])
            years = [r["year"] for r in rows]
            ax.plot(
                years, [r["gdp_per_head"] for r in rows], color=blue, lw=1.6, label="GDP per head"
            )
            ax.plot(
                years,
                [r["aic_per_head"] for r in rows],
                color=orange,
                lw=1.6,
                ls="--",
                label="Actual individual consumption per head",
            )
            ax.axhline(100, color=HOUSE_TEXT_SECONDARY, lw=0.7)
            ax.set_title(name)
            if geo == "PT":
                ax.scatter(
                    [2025],
                    [revised["GDP per head"]],
                    marker="o",
                    s=22,
                    facecolor="white",
                    edgecolor=blue,
                    zorder=5,
                )
                ax.scatter(
                    [2025],
                    [revised["Actual individual consumption per head"]],
                    marker="s",
                    s=20,
                    facecolor="white",
                    edgecolor=orange,
                    zorder=5,
                )
                ax.set_ylim(60, 100)
            else:
                ax.set_ylabel("EU27 = 100")
                ax.set_ylim(80, 250)
            house_axes(ax)
        figure.legend(axes[0].get_legend_handles_labels()[0], loc="b", ncols=2, frame=False)
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_lines, height_ratio=0.52, backend="ultraplot")

    labels = [
        "GDP per head",
        "National income per head",
        "Actual individual\nconsumption per head",
        "Mean equivalised\nhousehold income",
        "Median equivalised\nhousehold income",
    ]
    ie = [m["IE"] for m in results["measures"]]
    pt = [m["PT_official"] for m in results["measures"]]
    meta = FigureMetadata(
        figure_id="ladder-of-measures",
        title="Five measures of prosperity, 2025",
        caption=(
            "Five measures of prosperity, Ireland and Portugal, 2025, EU27 = 100 in purchasing "
            "power standards. National income is gross national income for Portugal and modified "
            "gross national income (GNI*) for Ireland, each against gross national income per "
            "head in the EU27. Household income is equivalised disposable income from the EU-SILC "
            "survey of 2025, which records incomes of 2024."
        ),
        alt_text=(
            "Dot plot of five measures. Ireland is at about 219 on GDP per head, 122 on national "
            "income, 94 on consumption and 112 on mean and median household income. Portugal is at "
            "about 82, 81, 88, 77 and 74."
        ),
        source=SOURCE,
        data_kind="empirical",
    )

    def draw_ladder(profile: FigureProfile) -> Any:
        figure, ax = house_figure(profile)
        ys = list(range(len(labels)))[::-1]
        for y, a, b in zip(ys, ie, pt, strict=True):
            ax.plot([b, a], [y, y], color=HOUSE_TEXT_SECONDARY, lw=0.9)
        ax.scatter(ie, ys, marker="o", s=26, color=blue, label="Ireland", zorder=5)
        ax.scatter(
            pt,
            ys,
            marker="o",
            s=26,
            facecolor="white",
            edgecolor=orange,
            label="Portugal",
            zorder=5,
        )
        ax.axvline(100, color=HOUSE_TEXT_SECONDARY, lw=0.7, ls=":")
        ax.set_yticks(ys, labels)
        ax.set_xlim(60, 230)
        ax.set_xlabel("EU27 = 100 (purchasing power standards)")
        house_axes(ax, grid="x")
        ax.legend(loc="lr", ncols=1, frame=False)
        house_title(figure, profile, meta.title)
        return figure

    export_pair(figures, meta, draw_ladder, height_ratio=0.5, backend="ultraplot")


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
    draw: Callable[[Path, Mapping[str, Any]], None] | None = draw_figures,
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
    (output / "results" / "results.json").write_text(
        json.dumps({k: v for k, v in results.items() if k != "series"}, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    write_csv(output / "results" / "indices_per_head.csv", results["series"])
    write_csv(output / "results" / "measures_2025.csv", results["measures"])
    write_csv(output / "results" / "primary_income_pt_2025.csv", results["primary_income_pt"])
    write_csv(output / "results" / "household_shares.csv", results["household_shares"])
    if draw is not None:
        draw(output, results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
