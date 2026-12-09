"""Part 5 preparation: DVF rows grouped into single-dwelling sales and aggregated."""

import csv
import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

PATH = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/eu-tax-incidence/parts/property-transfer-duties/prepare.py"
)

HEADER = (
    "Identifiant de document|Reference document|1 Articles CGI|2 Articles CGI|3 Articles CGI|"
    "4 Articles CGI|5 Articles CGI|No disposition|Date mutation|Nature mutation|Valeur fonciere|"
    "No voie|B/T/Q|Type de voie|Code voie|Voie|Code postal|Commune|Code departement|Code commune|"
    "Prefixe de section|Section|No plan|No Volume|1er lot|Surface Carrez du 1er lot|2eme lot|"
    "Surface Carrez du 2eme lot|3eme lot|Surface Carrez du 3eme lot|4eme lot|"
    "Surface Carrez du 4eme lot|5eme lot|Surface Carrez du 5eme lot|Nombre de lots|"
    "Code type local|Type local|Identifiant local|Surface reelle bati|Nombre pieces principales|"
    "Nature culture|Nature culture speciale|Surface terrain"
)


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eu_tax_incidence_part5_prepare", PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def row(
    date: str,
    nature: str,
    price: str,
    dep: str,
    commune: str,
    section: str,
    plan: str,
    type_code: str = "",
    surface: str = "",
    rooms: str = "",
    lot: str = "",
    disposition: str = "000001",
) -> str:
    fields = [""] * 43
    fields[7], fields[8], fields[9], fields[10] = disposition, date, nature, price
    fields[18], fields[19], fields[21], fields[22] = dep, commune, section, plan
    fields[24] = lot
    fields[35] = type_code
    fields[36] = {"1": "Maison", "2": "Appartement", "3": "Dépendance", "4": "Local"}.get(
        type_code, ""
    )
    fields[38], fields[39] = surface, rooms
    return "|".join(fields)


def fixture_rows() -> list[str]:
    rennes = ("35", "238")
    rows = []
    # House on two parcels with two cultures each: one sale, one dwelling.
    for plan in ("10", "11"):
        local = ("1", "100", "4") if plan == "10" else ("", "", "")
        for _culture in ("S", "J"):
            rows.append(row("03/03/2025", "Vente", "200000,00", *rennes, "AB", plan, *local))
    # Flat with a cellar: one sale.
    flat = ("15/03/2025", "Vente", "150000,00", *rennes, "AC", "5")
    rows.append(row(*flat, "2", "50", "2", "12"))
    rows.append(row(*flat, "3", "", "", "40"))
    # Two flats sold together: excluded.
    pair = ("20/03/2025", "Vente", "300000,00", *rennes, "AC", "6")
    rows.append(row(*pair, "2", "40", "2", "1"))
    rows.append(row(*pair, "2", "45", "2", "2"))
    # Flat with a shop: excluded.
    mixed = ("21/03/2025", "Vente", "400000,00", *rennes, "AC", "7")
    rows.append(row(*mixed, "2", "60", "3", "1"))
    rows.append(row(*mixed, "4", "80", "", "2"))
    # New flat sold off plan (VEFA).
    vefa = "Vente en l'état futur d'achèvement"
    rows.append(row("02/04/2025", vefa, "250000,00", "35", "240", "ZA", "1", "2", "62", "3", "101"))
    # Exchange: ignored. Zero price: dropped.
    rows.append(row("02/04/2025", "Echange", "100000,00", "35", "240", "ZA", "2", "1", "90", "4"))
    rows.append(row("03/04/2025", "Vente", "0,00", "35", "240", "ZA", "3", "1", "90", "4"))
    # Single-digit département code and a sale outside the window.
    rows.append(row("05/04/2025", "Vente", "120000,00", "1", "053", "B", "9", "1", "80", "4"))
    rows.append(row("05/04/2022", "Vente", "120000,00", "1", "053", "B", "9", "1", "80", "4"))
    return rows


def write_zip(folder: Path, name: str, rows: list[str]) -> Path:
    path = folder / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(name.removesuffix(".zip"), "\n".join([HEADER, *rows]) + "\n")
    return path


def test_number_and_month_parsing() -> None:
    module = load()
    assert module.french_number("123456,78") == pytest.approx(123456.78)
    assert module.french_number("") is None
    assert module.deed_month("05/04/2025") == "2025-04"
    assert module.deed_month("2025-04-05") is None
    assert module.departement_code("1") == "01"
    assert module.departement_code("2a") == "2A"
    assert module.departement_code("971") == "971"


def test_quantile_matches_type_7() -> None:
    module = load()
    assert module.quantile([1.0, 2.0, 3.0, 4.0], 0.5) == pytest.approx(2.5)
    assert module.quantile([1.0, 2.0, 3.0, 4.0], 0.25) == pytest.approx(1.75)
    assert module.quantile([5.0], 0.75) == pytest.approx(5.0)


def test_grouping_keeps_single_dwelling_sales(tmp_path: Path) -> None:
    module = load()
    path = write_zip(tmp_path, "valeursfoncieres-2025.txt.zip", fixture_rows())
    sales, profile = module.read_sales(path, "2023-01", "2026-06")
    cells = module.aggregate(sales, profile)
    counts = {key: cell.sales for key, cell in cells.items()}
    assert counts == {
        ("35", "2025-03", "sale", "house"): 1,
        ("35", "2025-03", "sale", "flat"): 1,
        ("35", "2025-04", "vefa", "flat"): 1,
        ("01", "2025-04", "sale", "house"): 1,
    }
    assert cells[("35", "2025-03", "sale", "house")].price_m2 == [pytest.approx(2000.0)]
    assert profile.rows == len(fixture_rows())
    assert profile.natures["Echange"] == 1
    assert profile.dwellings_per_disposition["2"] == 1
    assert profile.with_commercial == 1
    assert profile.unpriced == 1


def test_small_cells_have_no_price_statistics() -> None:
    module = load()
    cell = module.Cell(
        sales=3, prices=[1.0, 2.0, 3.0], price_m2=[10.0, 20.0, 30.0], surfaces=[1.0, 1.0, 1.0]
    )
    output = module.cell_row(("35", "2025-03", "sale", "flat"), cell)
    assert output["sales"] == "3"
    assert output["median_price_m2"] == ""
    big = module.Cell(
        sales=11,
        prices=[1.0] * 11,
        price_m2=[float(v) for v in range(100, 111)],
        surfaces=[50.0] * 11,
    )
    assert module.cell_row(("35", "2025-03", "sale", "flat"), big)["median_price_m2"] == "105.0000"


def test_checksums_and_outputs(tmp_path: Path) -> None:
    module = load()
    path = write_zip(tmp_path, "valeursfoncieres-2025.txt.zip", fixture_rows())
    sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="no SHA-256"):
        module.verified_files(tmp_path, {path.name: {"sha1": sha1}})
    with pytest.raises(ValueError, match="differs"):
        module.verified_files(tmp_path, {path.name: {"sha1": "0" * 40, "sha256": sha256}})
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "dvf_files": {path.name: {"sha1": sha1, "sha256": sha256}},
                "dvf_months": ["2023-01", "2026-06"],
            }
        )
    )
    out = tmp_path / "out"
    module.main(["--config", str(config), "--dvf-root", str(tmp_path), "--output-dir", str(out)])
    with (out / "dvf_residential_monthly.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert [(r["departement"], r["month"], r["nature"], r["type"]) for r in rows] == [
        ("01", "2025-04", "sale", "house"),
        ("35", "2025-03", "sale", "flat"),
        ("35", "2025-03", "sale", "house"),
        ("35", "2025-04", "vefa", "flat"),
    ]
    profile = json.loads((out / "dvf_profile.json").read_text())
    assert profile["national_sales_by_month"] == {"2025-03": 2, "2025-04": 1}
    first = (out / "dvf_residential_monthly.csv").read_bytes()
    module.main(["--config", str(config), "--dvf-root", str(tmp_path), "--output-dir", str(out)])
    assert (out / "dvf_residential_monthly.csv").read_bytes() == first
