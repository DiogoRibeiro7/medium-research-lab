"""End-to-end deterministic scenario checks, independent cash-flow identities."""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path
from typing import ClassVar

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/economics/productive-investment-capital-labour-tax"
)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _find(rows: list[dict[str, str]], **criteria: str) -> dict[str, str]:
    matches = [row for row in rows if all(row[k] == v for k, v in criteria.items())]
    if len(matches) != 1:
        raise AssertionError(f"expected exactly one row for {criteria}, got {len(matches)}")
    return matches[0]


def _execute(config: Path, destination: Path, *, tables_only: bool = True) -> None:
    command = [
        sys.executable, str(STUDY / "analysis.py"),
        "--config", str(config), "--output-dir", str(destination),
    ]
    if tables_only:
        command.append("--tables-only")
    # CI runs before wheel installation. A child process does not inherit pytest's sys.path.
    env = os.environ.copy()
    src = str(Path(__file__).resolve().parents[1] / "src")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (src, env.get("PYTHONPATH"))))
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=90, env=env)
    except subprocess.CalledProcessError as exc:
        exc.add_note(exc.stderr.decode("utf-8", errors="replace"))
        raise


@unittest.skipUnless(
    importlib.util.find_spec("matplotlib") and importlib.util.find_spec("ultraplot"),
    "publication figures require the figures extra",
)
class PublicationFigureTests(unittest.TestCase):
    def test_full_declared_outputs_and_replay(self) -> None:
        """Exercise the default entrypoint and byte-for-byte reproduction."""
        spec = json.loads((STUDY / "run.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first, replay = root / "first", root / "replay"
            _execute(STUDY / "config.json", first, tables_only=False)
            _execute(STUDY / "config.json", replay, tables_only=False)
            for bundle in (first, replay):
                self.assertEqual(
                    set(spec["outputs"]),
                    {p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()},
                )
            for name in spec["outputs"]:
                self.assertEqual((first / name).read_bytes(), (replay / name).read_bytes(), name)
            directories = {p.name for p in (first / "figures").iterdir()}
            self.assertEqual(directories, {
                "follow-the-money", "personal-tax-rates", "integrated-burden",
                "timing-and-inflation",
            })
            for figure_id in directories:
                bundle = first / "figures" / figure_id
                metadata = json.loads((bundle / "figure.json").read_text(encoding="utf-8"))
                self.assertEqual(metadata["figure_id"], figure_id)
                self.assertEqual(metadata["data_kind"], "theoretical")
                self.assertTrue(all(metadata[key] for key in ("caption", "alt_text", "source")))
                self.assertEqual(
                    {item["path"] for item in metadata["artifacts"]}, {"medium.png", "print.pdf"}
                )
                self.assertTrue((bundle / "medium.png").read_bytes().startswith(b"\x89PNG"))
                self.assertTrue((bundle / "print.pdf").read_bytes().startswith(b"%PDF-"))


class ScenarioTests(unittest.TestCase):
    output: ClassVar[Path]
    personal: ClassVar[list[dict[str, str]]]
    integrated: ClassVar[list[dict[str, str]]]
    timing: ClassVar[list[dict[str, str]]]
    aggregation: ClassVar[list[dict[str, str]]]
    lumps: ClassVar[list[dict[str, str]]]

    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.output = Path(temp.name) / "first"
        _execute(STUDY / "config.json", cls.output)
        cls.personal = _rows(cls.output / "personal_tax.csv")
        cls.integrated = _rows(cls.output / "integrated_burden.csv")
        cls.timing = _rows(cls.output / "timing_inflation.csv")
        cls.aggregation = _rows(cls.output / "aggregation_sensitivity.csv")
        cls.lumps = _rows(cls.output / "lump_vs_annual.csv")

    def test_declared_outputs_and_replay(self) -> None:
        spec = json.loads((STUDY / "run.json").read_text(encoding="utf-8"))
        table_outputs = {name for name in spec["outputs"] if "/" not in name}
        self.assertEqual(table_outputs, {p.name for p in self.output.iterdir()})
        with tempfile.TemporaryDirectory() as temp:
            replay = Path(temp) / "replay"
            _execute(STUDY / "config.json", replay)
            for name in table_outputs:
                self.assertEqual((self.output / name).read_bytes(), (replay / name).read_bytes())

    def test_personal_comparison(self) -> None:
        cases = {
            row["case_id"]: row for row in self.personal if D(row["amount_eur"]) == D("250000")
        }
        self.assertEqual(D(cases["gain_365d"]["irs_eur"]), D("70000"))
        self.assertEqual(D(cases["gain_3y"]["irs_eur"]), D("63000"))
        self.assertEqual(D(cases["gain_5y"]["irs_eur"]), D("56000"))
        self.assertEqual(D(cases["gain_8y"]["irs_eur"]), D("49000"))
        self.assertEqual(cases["gain_364d"]["mandatory_aggregation"], "True")
        self.assertEqual(D(cases["gain_364d"]["irs_eur"]), D("112691.347"))
        self.assertEqual(D(cases["gain_8y"]["employee_ssc_eur"]), D("0"))
        wage = cases["wage_credit"]
        self.assertEqual(D(wage["employee_ssc_eur"]), D("27500"))
        for row in self.personal:
            amount = D(row["amount_eur"])
            personal = D(row["irs_eur"]) + D(row["employee_ssc_eur"])
            self.assertAlmostEqual(D(row["net_personal_income_eur"]), amount - personal, places=9)
            self.assertAlmostEqual(D(row["personal_burden_rate"]), personal / amount, places=10)

    def test_low_income_counterexample(self) -> None:
        wage = _find(self.personal, case_id="wage_credit", amount_eur="12880.000000000000")
        dividend = _find(
            self.personal, case_id="dividend_separate", amount_eur="12880.000000000000"
        )
        self.assertEqual(D(wage["irs_eur"]), D("0"))
        self.assertEqual(D(dividend["irs_effective_rate"]), D("0.28"))

    def test_integrated_common_denominator(self) -> None:
        for row in self.integrated:
            total = D(row["resource_eur"])
            deductions = sum(
                (D(row[k]) for k in (
                    "corporate_tax_eur", "employer_ssc_eur", "employee_ssc_eur",
                    "personal_irs_eur",
                )),
                D("0"),
            )
            self.assertAlmostEqual(D(row["net_personal_income_eur"]), total - deductions, places=9)
            self.assertAlmostEqual(D(row["integrated_burden_rate"]), deductions / total, places=10)
        example = _find(
            self.integrated, case_id="distributed_profit",
            resource_eur="100000.000000000000", corporate_rate="0.190000000000",
        )
        self.assertEqual(D(example["integrated_burden_rate"]), D("0.4168"))

    def test_aggregation_at_exact_threshold(self) -> None:
        other = "80000.000000000000"
        gain = "6634.000000000000"
        short = _find(
            self.aggregation, case_id="gain_364d", other_taxable_income_eur=other,
            net_gain_eur=gain, elect_aggregation="False",
        )
        long = _find(
            self.aggregation, case_id="gain_365d", other_taxable_income_eur=other,
            net_gain_eur=gain, elect_aggregation="False",
        )
        self.assertEqual(short["mandatory_aggregation"], "True")
        self.assertEqual(long["mandatory_aggregation"], "False")
        self.assertEqual(D(short["effective_gain_irs_rate"]), D("0.471"))
        self.assertEqual(D(long["effective_gain_irs_rate"]), D("0.28"))

    def test_timing_isolated_mechanisms(self) -> None:
        criteria = {
            "years": "8", "annual_nominal_return": "0.050000000000",
            "annual_inflation": "0.020000000000",
        }
        by_case = {
            name: _find(self.timing, case_id=name, **criteria) for name in (
                "annual_flat", "deferred_flat", "deferred_relief_nominal_basis",
                "deferred_relief_article50_2026",
            )
        }
        annual = D("100000") * (D("1") + D("0.05") * D("0.72")) ** 8
        gross = D("100000") * D("1.05") ** 8
        deferred = gross - (gross - D("100000")) * D("0.28")
        relieved = gross - (gross - D("100000")) * D("0.196")
        indexed = gross - (gross - D("120000")) * D("0.196")
        for (case, row), expected in zip(by_case.items(), (annual, deferred, relieved, indexed),
                                         strict=True):
            with self.subTest(case=case):
                self.assertAlmostEqual(D(row["net_terminal_eur"]), expected, places=9)
        self.assertGreater(deferred, annual)
        self.assertGreater(relieved, deferred)
        self.assertGreater(indexed, relieved)
        for row in self.timing:
            real_cost = D(row["real_terminal_wealth_cost_eur"])
            real_gain = D(row["gross_real_gain_start_eur"])
            net_gain = D(row["net_real_gain_start_eur"])
            self.assertAlmostEqual(real_cost, real_gain - net_gain, places=9)

    def test_inflation_is_not_statutory_indexation(self) -> None:
        nominal = _find(
            self.timing, case_id="deferred_relief_nominal_basis", years="8",
            annual_nominal_return="0.020000000000", annual_inflation="0.040000000000",
        )
        no_inflation = _find(
            self.timing, case_id="deferred_relief_nominal_basis", years="8",
            annual_nominal_return="0.020000000000", annual_inflation="0.000000000000",
        )
        self.assertLess(D(nominal["gross_real_gain_start_eur"]), D("0"))
        self.assertGreater(D(nominal["nominal_tax_cash_sum_eur"]), D("0"))
        self.assertEqual(nominal["cost_share_of_positive_real_gain"], "")
        self.assertEqual(
            nominal["nominal_tax_cash_sum_eur"], no_inflation["nominal_tax_cash_sum_eur"]
        )
        two_year = _find(
            self.timing, case_id="deferred_relief_article50_2026", years="2",
            annual_nominal_return="0.050000000000", annual_inflation="0.000000000000",
        )
        self.assertEqual(D(two_year["basis_coefficient"]), D("1"))

    def test_lump_cashflow_purchasing_power(self) -> None:
        criteria = {
            "nominal_total_income_eur": "100000.000000000000", "years": "8",
            "annual_inflation": "0.040000000000",
        }
        annual = _find(self.lumps, case_id="equal_annual_wages", **criteria)
        terminal = _find(self.lumps, case_id="single_terminal_gain", **criteria)
        factor = sum((D("1.04") ** -n for n in range(1, 9)), D("0"))
        self.assertAlmostEqual(
            D(annual["gross_cashflows_start_purchasing_power_eur"]),
            D("12500") * factor, places=9,
        )
        self.assertAlmostEqual(
            D(terminal["net_cashflows_start_purchasing_power_eur"]),
            D("80400") / D("1.04") ** 8, places=9,
        )
        self.assertGreater(
            D(annual["gross_cashflows_start_purchasing_power_eur"]),
            D(terminal["gross_cashflows_start_purchasing_power_eur"]),
        )

    def test_summary_crossing_is_sampled(self) -> None:
        summary = json.loads((self.output / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["row_counts"]["personal_tax.csv"], len(self.personal))
        self.assertEqual(summary["row_counts"]["timing_inflation.csv"], len(self.timing))
        for case, crossing in summary["wage_irs_crossing_grid_brackets"].items():
            self.assertIsNotNone(crossing)
            below = crossing["previous_sample_eur"]
            above = crossing["first_sample_wage_irs_higher_eur"]
            for amount, expected in ((below, False), (above, True)):
                wage = _find(self.personal, case_id="wage_credit", amount_eur=amount)
                capital = _find(self.personal, case_id=case, amount_eur=amount)
                self.assertEqual(
                    D(wage["irs_effective_rate"]) > D(capital["irs_effective_rate"]), expected
                )

    def test_invalid_coefficient_coverage_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = json.loads((STUDY / "config.json").read_text(encoding="utf-8"))
            del config["article50_coefficients_2026"]["2018"]
            config_path = root / "bad.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(subprocess.CalledProcessError):
                _execute(config_path, root / "rejected")
            self.assertFalse((root / "rejected").exists())

    def test_alternative_configuration_requires_tables_only(self) -> None:
        """A changed assumption must not inherit the fixed publication captions."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = json.loads((STUDY / "config.json").read_text(encoding="utf-8"))
            config["initial_principal_eur"] = "50000"
            config_path = root / "alternative.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(subprocess.CalledProcessError) as error:
                _execute(config_path, root / "rejected", tables_only=False)
            self.assertIn(
                b"publication figures require the declared config", error.exception.stderr
            )
            self.assertFalse((root / "rejected").exists())
            _execute(config_path, root / "tables")
            self.assertTrue((root / "tables" / "timing_inflation.csv").is_file())
            self.assertFalse((root / "tables" / "figures").exists())
