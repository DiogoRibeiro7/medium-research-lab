"""Offline unit tests for the lottery fiscal study (synthetic data only)."""

import csv
import hashlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from typing import Any

STUDY = Path(__file__).resolve().parents[1] / "studies/economics/state-lottery-incidence"
M: dict[str, Any] = runpy.run_path(str(STUDY / "analysis.py"))


class TestLotteryIncidence(unittest.TestCase):
    def test_digest_is_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "input.csv"
            path.write_bytes(b"test")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(M["verified"](root, {"path": "input.csv", "sha256": digest}), path)
            with self.assertRaisesRegex(ValueError, "Digest"):
                M["verified"](root, {"path": "input.csv", "sha256": "0" * 64})

    def test_account_identity(self) -> None:
        cls = M["Account"]
        row = cls(2024, "01", "A", 100, 60, 10, 25, 40, 5)
        self.assertEqual(row.residual, 5)
        with self.assertRaisesRegex(ValueError, "residual"):
            cls(2024, "01", "A", 100, 60, 10, 25, 40, 0)
        self.assertIsNone(M["rate"](0, 0))

    def test_cpi_coverage_rejects_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps([{}, [
                {"countryiso3code": "USA", "date": "2024",
                 "indicator": {"id": "FP.CPI.TOTL"}, "value": 100}
            ]]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Incomplete CPI"):
                M["cpi"](path)

    def test_population_excludes_dc_and_territories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "population.csv"
            rows = [
                ["040", state, 1000] for state in sorted(M["STATES"])
            ] + [["040", "11", 1000], ["040", "72", 1000], ["010", "00", 52000]]
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["SUMLEV", "STATE", "POPESTIMATE2024"])
                writer.writerows(rows)
            out = M["population"](path, [2024])
            self.assertEqual(len(out), 50)
            self.assertEqual(sum(out.values()), 50000)
            self.assertNotIn((2024, "11"), out)

    def test_metrics_and_fixed_cohort(self) -> None:
        cls = M["Account"]
        panel: dict[tuple[int, str], Any] = {}
        pop: dict[tuple[int, str], int] = {}
        for y in M["YEARS"]:
            for index, state in enumerate(sorted(M["STATES"])):
                sales = 0 if index == 0 else 100 * (y - 2010)
                prizes = sales * 3 // 5
                retention = sales - prizes
                admin = retention // 4
                panel[y, state] = cls(
                    y, state, state, sales, prizes, admin, retention - admin, retention, 0
                )
                pop[y, state] = 1000 if index == 0 else 2000
            values = [
                sum(getattr(panel[y, s], key) for s in M["STATES"]) for key in M["MONEY"]
            ]
            panel[y, "00"] = cls(y, "00", "US", *values)
        prices = {y: 200.0 if y == 2024 else 100.0 for y in M["YEARS"]}
        result = M["analyse"](panel, pop, prices)
        last = result["national"][-1]
        self.assertAlmostEqual(last["gross_retention_share"], 0.4)
        self.assertEqual(last["positive_sales_states"], 49)
        self.assertEqual(last["resident_population_50_states"], 99000)
        self.assertAlmostEqual(last["retention_2024_usd_per_resident"], 49 * 560000 / 99000)
        self.assertAlmostEqual(
            last["positive_sales_retention_2024_usd_per_resident"], 280.0
        )
        self.assertEqual(
            set(result["real_per_resident_change_percent"]), {"2012_2019", "2020_2024"}
        )
        self.assertEqual(result["fixed_positive_sales_states_2020_2024"]["n"], 49)
        self.assertEqual(len(result["states_2024"]), 50)
        self.assertEqual(M["percentile"]([10, 20, 30, 40], 0.25), 17.5)
        first = result["national"][0]
        self.assertEqual(first["sales_2024_usd"], 2 * first["sales_nominal_usd"])


if __name__ == "__main__":
    unittest.main()
