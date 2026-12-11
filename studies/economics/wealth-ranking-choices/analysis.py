"""Rank European markets and the US by wealth under every defensible choice; no downloads.

Reads the transcribed UBS tables next to this file and three registry files pinned in
inputs.json (OECD wealth surveys, World Bank conversions, ECB year-end rates). Every
digest is checked before a file is read.

    python analysis.py --registry /path/to/data-checkout --output /path/to/new-dir
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STUDY = Path(__file__).resolve().parent
UBS_FILE = STUDY / "ubs-gwr-2026-tables.json"
INPUTS_FILE = STUDY / "inputs.json"

EUROPE_AND_US = {
    "AUT",
    "BEL",
    "CHE",
    "CYP",
    "CZE",
    "DEU",
    "DNK",
    "ESP",
    "EST",
    "FIN",
    "FRA",
    "GBR",
    "GRC",
    "HRV",
    "HUN",
    "IRL",
    "ISL",
    "ITA",
    "LTU",
    "LUX",
    "LVA",
    "MLT",
    "NLD",
    "NOR",
    "POL",
    "PRT",
    "ROU",
    "SVK",
    "SVN",
    "SWE",
    "USA",
}
CURRENCY = {
    "CHE": "CHF",
    "GBR": "GBP",
    "SWE": "SEK",
    "NOR": "NOK",
    "DNK": "DKK",
    "ISL": "ISK",
    "USA": "USD",
    "CZE": "CZK",
    "HUN": "HUF",
    "POL": "PLN",
    "ROU": "RON",
}
EURO = "EUR"
UBS_YEAR = 2025
CURRENCIES = ("market", "ppp_gdp", "ppp_consumption")
DIMENSIONS = ("source", "statistic", "unit", "currency", "wealth")


def currency_of(iso3: str) -> str:
    """National currency in 2025 for the markets in scope."""
    return CURRENCY.get(iso3, EURO)


@dataclass(frozen=True)
class Spec:
    """One way of measuring wealth for ranking: a point in the choice space."""

    source: str
    statistic: str
    unit: str
    currency: str
    wealth: str
    values: Mapping[str, float] = field(compare=False, hash=False)

    @property
    def key(self) -> str:
        return "/".join((self.source, self.statistic, self.unit, self.currency, self.wealth))


def sha256(path: Path) -> str:
    """Hex digest of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified(root: Path, entry: Mapping[str, str]) -> Path:
    """Path of a pinned registry file, refused if its bytes differ from the pin."""
    path = root / entry["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned input: {entry['path']}")
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"Digest mismatch: {entry['path']}")
    return path


# ------------------------------------------------------------------ inputs


def load_ubs(path: Path = UBS_FILE) -> dict[str, Any]:
    """The transcribed UBS tables; ranks and markets must be complete and consistent."""
    ubs: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    for table in ("average_per_adult_usd", "median_per_adult_usd"):
        rows = ubs[table]["rows"]
        if [r["rank"] for r in rows] != list(range(1, len(rows) + 1)):
            raise ValueError(f"{table}: ranks must run 1..n")
        values = [r["usd"] for r in rows]
        if values != sorted(values, reverse=True):
            raise ValueError(f"{table}: values must decrease with rank")
    return ubs


def ubs_table(ubs: Mapping[str, Any], name: str) -> dict[str, float]:
    """iso3 -> value for one UBS table."""
    rows = ubs[name]["rows"]
    return {r["iso3"]: float(r["usd"]) for r in rows}


def wdi_series(path: Path) -> dict[tuple[str, int], float]:
    """(iso3, year) -> value from one WDI API v2 JSON response; nulls are dropped."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    header, rows = payload[0], payload[1]
    if int(header["pages"]) != 1:
        raise ValueError(f"{path.name}: expected a single page")
    out: dict[tuple[str, int], float] = {}
    for row in rows:
        if row["value"] is not None:
            out[(row["countryiso3code"], int(row["date"]))] = float(row["value"])
    return out


def ecb_year_end(path: Path, year: int = UBS_YEAR) -> dict[str, float]:
    """Currency -> units per euro on the last reference date of the year."""
    last: dict[str, tuple[str, float]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            day, value = row["TIME_PERIOD"], row["OBS_VALUE"]
            if not day.startswith(str(year)) or not value:
                continue
            currency = row["CURRENCY"]
            if currency not in last or day > last[currency][0]:
                last[currency] = (day, float(value))
    return {currency: value for currency, (_, value) in last.items()}


def per_usd_year_end(iso3: str, per_euro: Mapping[str, float]) -> float:
    """National currency per US dollar at end of year, from euro cross rates."""
    currency = currency_of(iso3)
    if currency == "USD":
        return 1.0
    usd = per_euro["USD"]
    return 1.0 / usd if currency == EURO else per_euro[currency] / usd


def oecd_latest(path: Path) -> dict[str, dict[str, float]]:
    """Latest survey per country: year, mean and median per household, mean per person."""
    keys = {
        ("XDC_HH", "MEAN"): "mean_household",
        ("XDC_HH", "MEDIAN"): "median_household",
        ("XDC_PS", "MEAN"): "mean_person",
    }
    data: dict[str, dict[int, dict[str, float]]] = {}
    currencies: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["MEASURE"] != "NW" or row["PRICE_BASE"] != "V" or not row["OBS_VALUE"]:
                continue
            name = keys.get((row["UNIT_MEASURE"], row["STATISTICAL_OPERATION"]))
            if name is None:
                continue
            iso3, year = row["REF_AREA"], int(row["TIME_PERIOD"])
            data.setdefault(iso3, {}).setdefault(year, {})[name] = float(row["OBS_VALUE"])
            currencies[iso3] = row["CURRENCY"]
    out: dict[str, dict[str, float]] = {}
    for iso3, years in data.items():
        complete = [y for y, v in years.items() if len(v) == len(keys)]
        if complete:
            year = max(complete)
            out[iso3] = {"year": float(year), **years[year]}
            if iso3 in EUROPE_AND_US and currencies[iso3] != currency_of(iso3):
                raise ValueError(f"{iso3}: OECD currency {currencies[iso3]} unexpected")
    return out


@dataclass(frozen=True)
class Conversions:
    """World Bank and ECB inputs needed to move between currency bases and units."""

    ppp_gdp: Mapping[tuple[str, int], float]
    ppp_consumption: Mapping[tuple[str, int], float]
    fx_average: Mapping[tuple[str, int], float]
    adult_share: Mapping[tuple[str, int], float]
    per_euro_year_end: Mapping[str, float]


def adult_shares(
    wdi: Mapping[str, Mapping[tuple[str, int], float]],
) -> dict[tuple[str, int], float]:
    """Share of the population aged 20 and over: total minus 0-14 minus 15-19."""
    out = {}
    for key, total in wdi["SP.POP.TOTL"].items():
        try:
            young = wdi["SP.POP.0014.TO"][key]
            teens = (
                wdi["SP.POP.1519.FE.5Y"][key] / 100 * wdi["SP.POP.TOTL.FE.IN"][key]
                + wdi["SP.POP.1519.MA.5Y"][key] / 100 * wdi["SP.POP.TOTL.MA.IN"][key]
            )
        except KeyError:
            continue
        out[key] = (total - young - teens) / total
    return out


def load_conversions(root: Path, inputs: Mapping[str, Any]) -> Conversions:
    """Read and check the pinned World Bank and ECB files."""
    wdi_entries = inputs["world_bank_wdi"]
    wdi = {name: wdi_series(verified(root, entry)) for name, entry in wdi_entries.items()}
    ecb = ecb_year_end(verified(root, inputs["ecb_year_end"]))
    return Conversions(
        ppp_gdp=wdi["PA.NUS.PPP"],
        ppp_consumption=wdi["PA.NUS.PRVT.PP"],
        fx_average=wdi["PA.NUS.FCRF"],
        adult_share=adult_shares(wdi),
        per_euro_year_end=ecb,
    )


# ------------------------------------------------------------------ specifications


def convert(
    value: float, iso3: str, year: int, basis: str, conv: Conversions, *, ubs: bool
) -> float:
    """National-currency (OECD) or year-end-dollar (UBS) value on the requested basis."""
    if ubs:
        if basis == "market":
            return value
        value *= per_usd_year_end(iso3, conv.per_euro_year_end)
    elif basis == "market":
        return value / conv.fx_average[(iso3, year)]
    factor = conv.ppp_gdp if basis == "ppp_gdp" else conv.ppp_consumption
    return value / factor[(iso3, year)]


def ubs_values(
    raw: Mapping[str, float],
    countries: Sequence[str],
    basis: str,
    conv: Conversions,
    scale: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """UBS dollar values on one currency basis, optionally rescaled (per person, gross)."""
    return {
        c: convert(raw[c], c, UBS_YEAR, basis, conv, ubs=True) * (scale[c] if scale else 1.0)
        for c in countries
    }


def gross_specs(ubs: Mapping[str, Any], conv: Conversions, countries: Sequence[str]) -> list[Spec]:
    """Net and gross mean per adult on the markets the UBS debt table covers."""
    mean = ubs_table(ubs, "average_per_adult_usd")
    debt = {r["iso3"]: float(r["percent"]) for r in ubs["debt_share_of_gross_wealth"]["rows"]}
    gross = {c: 1.0 / (1.0 - debt[c] / 100.0) for c in countries}
    specs = []
    for basis in CURRENCIES:
        specs.append(
            Spec("UBS", "mean", "adult", basis, "net", ubs_values(mean, countries, basis, conv))
        )
        specs.append(
            Spec(
                "UBS",
                "mean",
                "adult",
                basis,
                "gross",
                ubs_values(mean, countries, basis, conv, gross),
            )
        )
    return specs


def build_specs(
    ubs: Mapping[str, Any],
    oecd: Mapping[str, Mapping[str, float]],
    conv: Conversions,
    countries: Iterable[str],
    *,
    with_oecd: bool = True,
) -> list[Spec]:
    """Every specification the published data support, on one set of countries."""
    countries = sorted(countries)
    mean = ubs_table(ubs, "average_per_adult_usd")
    median = ubs_table(ubs, "median_per_adult_usd")
    debt = {r["iso3"]: float(r["percent"]) for r in ubs["debt_share_of_gross_wealth"]["rows"]}
    specs: list[Spec] = []
    share = {c: conv.adult_share[(c, UBS_YEAR)] for c in countries}
    gross = (
        {c: 1.0 / (1.0 - debt[c] / 100.0) for c in countries}
        if all(c in debt for c in countries)
        else None
    )
    for basis in CURRENCIES:
        specs.append(
            Spec("UBS", "mean", "adult", basis, "net", ubs_values(mean, countries, basis, conv))
        )
        specs.append(
            Spec("UBS", "median", "adult", basis, "net", ubs_values(median, countries, basis, conv))
        )
        specs.append(
            Spec(
                "UBS",
                "mean",
                "person",
                basis,
                "net",
                ubs_values(mean, countries, basis, conv, share),
            )
        )
        if gross is not None:
            specs.append(
                Spec(
                    "UBS",
                    "mean",
                    "adult",
                    basis,
                    "gross",
                    ubs_values(mean, countries, basis, conv, gross),
                )
            )
        if not with_oecd:
            continue
        for stat, unit, column in (
            ("mean", "household", "mean_household"),
            ("median", "household", "median_household"),
            ("mean", "person", "mean_person"),
        ):
            values = {
                c: convert(oecd[c][column], c, int(oecd[c]["year"]), basis, conv, ubs=False)
                for c in countries
            }
            specs.append(Spec("OECD", stat, unit, basis, "net", values))
    return specs


# ------------------------------------------------------------------ statistics


def ranks(values: Mapping[str, float]) -> dict[str, int]:
    """1 = highest. Ties are not expected in published estimates and are refused."""
    ordered = sorted(values, key=lambda c: (-values[c], c))
    if len(set(values.values())) != len(values):
        raise ValueError("Tied values: ranking undefined without a tie rule")
    return {c: i + 1 for i, c in enumerate(ordered)}


def kendall_tau_b(a: Sequence[float], b: Sequence[float]) -> float:
    """Kendall's tau-b for two equally long sequences."""
    concordant = discordant = ties_a = ties_b = 0
    for i, j in itertools.combinations(range(len(a)), 2):
        da, db = a[i] - a[j], b[i] - b[j]
        if da == 0 and db == 0:
            continue
        if da == 0:
            ties_a += 1
        elif db == 0:
            ties_b += 1
        elif (da > 0) == (db > 0):
            concordant += 1
        else:
            discordant += 1
    n0 = concordant + discordant
    denominator = ((n0 + ties_a) * (n0 + ties_b)) ** 0.5
    return (concordant - discordant) / denominator if denominator else float("nan")


def one_factor(
    specs: Sequence[Spec], rank_table: Mapping[str, Mapping[str, int]]
) -> dict[str, dict[str, float]]:
    """Mean absolute rank change over spec pairs that differ in exactly one dimension."""
    out: dict[str, dict[str, float]] = {}
    for dim in DIMENSIONS:
        changes: list[float] = []
        pairs = 0
        for s, t in itertools.combinations(specs, 2):
            differing = [d for d in DIMENSIONS if getattr(s, d) != getattr(t, d)]
            if differing != [dim]:
                continue
            pairs += 1
            changes += [abs(rank_table[s.key][c] - rank_table[t.key][c]) for c in rank_table[s.key]]
        if pairs:
            out[dim] = {
                "pairs": float(pairs),
                "mean_absolute_rank_change": statistics.fmean(changes),
                "share_of_countries_moving": sum(c > 0 for c in changes) / len(changes),
                "largest_move": max(changes),
            }
    return out


def comparison_sets(ubs: Mapping[str, Any], oecd: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """S: Europe and US in both UBS lists. S*: the members of S the OECD database covers."""
    both = set(ubs_table(ubs, "average_per_adult_usd")) & set(
        ubs_table(ubs, "median_per_adult_usd")
    )
    s = sorted(c for c in both if c in EUROPE_AND_US)
    return s, [c for c in s if c in oecd]


def multiverse(specs: Sequence[Spec], countries: Sequence[str]) -> dict[str, object]:
    """Ranks, per-country ranges, rank correlations and one-factor sensitivity on one set."""
    rank_table = {spec.key: ranks(spec.values) for spec in specs}
    by_country = {}
    for c in countries:
        rs = [rank_table[k][c] for k in rank_table]
        by_country[c] = {
            "best": min(rs),
            "worst": max(rs),
            "median": statistics.median(rs),
            "range": max(rs) - min(rs),
        }
    keys = list(rank_table)
    tau = {
        f"{a}|{b}": kendall_tau_b(
            [rank_table[a][c] for c in countries], [rank_table[b][c] for c in countries]
        )
        for a, b in itertools.combinations(keys, 2)
    }
    return {
        "countries": list(countries),
        "specifications": [
            {
                "key": sp.key,
                "source": sp.source,
                "statistic": sp.statistic,
                "unit": sp.unit,
                "currency": sp.currency,
                "wealth": sp.wealth,
                "values": dict(sp.values),
            }
            for sp in specs
        ],
        "ranks": rank_table,
        "by_country": by_country,
        "kendall_tau_b": tau,
        "kendall_tau_b_summary": {
            "min": min(tau.values()),
            "median": statistics.median(tau.values()),
            "max": max(tau.values()),
        },
        "one_factor": one_factor(specs, rank_table),
    }


def analyse(
    ubs: Mapping[str, Any], oecd: Mapping[str, Mapping[str, float]], conv: Conversions
) -> dict[str, object]:
    """Everything the article reports, as plain numbers."""
    s, s_star = comparison_sets(ubs, oecd)
    debt_rows = ubs["debt_share_of_gross_wealth"]["rows"]
    covered = [c for c in s if c in {r["iso3"] for r in debt_rows}]
    mean = ubs_table(ubs, "average_per_adult_usd")
    median = ubs_table(ubs, "median_per_adult_usd")
    ubs_rank = {
        t: {r["iso3"]: r["rank"] for r in ubs[t]["rows"]}
        for t in ("average_per_adult_usd", "median_per_adult_usd")
    }
    set_s = {
        "countries": s,
        "mean_rank_in_s": ranks({c: mean[c] for c in s}),
        "median_rank_in_s": ranks({c: median[c] for c in s}),
        "world_rank_mean": {c: ubs_rank["average_per_adult_usd"][c] for c in s},
        "world_rank_median": {c: ubs_rank["median_per_adult_usd"][c] for c in s},
        "mean_to_median": {c: mean[c] / median[c] for c in s},
    }
    return {
        "schema_version": 1,
        "comparison_set_s": set_s,
        "oecd_survey_year": {c: int(oecd[c]["year"]) for c in s_star},
        "adult_share_2025": {c: conv.adult_share[(c, UBS_YEAR)] for c in s},
        "per_usd_year_end_2025": {c: per_usd_year_end(c, conv.per_euro_year_end) for c in s},
        "ubs_on_s": multiverse(build_specs(ubs, oecd, conv, s, with_oecd=False), s),
        "all_on_s_star": multiverse(build_specs(ubs, oecd, conv, s_star), s_star),
        "gross_on_covered": multiverse(gross_specs(ubs, conv, covered), covered),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run on a local registry checkout; refuse to overwrite earlier output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = json.loads(INPUTS_FILE.read_text(encoding="utf-8"))
    ubs = load_ubs()
    oecd = oecd_latest(verified(args.registry, inputs["oecd_wealth_distribution"]))
    conv = load_conversions(args.registry, inputs)
    result: dict[str, Any] = analyse(ubs, oecd, conv)
    args.output.mkdir(parents=False, exist_ok=False)
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    for name in ("ubs_on_s", "all_on_s_star", "gross_on_covered"):
        block = result[name]
        with (args.output / f"ranks-{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            keys = list(block["ranks"])
            writer.writerow(["iso3", *keys])
            for c in block["countries"]:
                writer.writerow([c, *(block["ranks"][k][c] for k in keys)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
