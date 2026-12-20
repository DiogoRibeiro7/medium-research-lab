"""Offline regression tests for hourly normalization and immutable source pins."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/machine-learning/cooperative-deepnet-load-forecasting"
)
MODEL = runpy.run_path(str(STUDY / "source_data.py"))


class SourceTests(unittest.TestCase):
    def test_quarter_hour_means_not_sums(self) -> None:
        result = MODEL["normalize_hourly"](
            list(range(0, 7200, 900)), [10, 20, 30, 40, 100, 100, 100, 100]
        )
        self.assertEqual(result.values, (25.0, 100.0))
        self.assertEqual(result.cadence_seconds, 900)

    def test_invalid_quarter_hour_excludes_bin(self) -> None:
        result = MODEL["normalize_hourly"](
            list(range(0, 7200, 900)), [1, None, 2, 3, 4, -1, float("nan"), 5]
        )
        self.assertEqual(result.values, (None, None))
        self.assertEqual(result.invalid_source_rows, 3)

    def test_irregular_and_partial_grids_fail(self) -> None:
        for grid in ([0, 0], [0, 900, 2700, 3600], [900, 1800, 2700]):
            with self.assertRaises(ValueError):
                MODEL["normalize_hourly"](grid, [1] * len(grid))

    def test_select_only_actual_load_and_check_licence(self) -> None:
        payload = {
            "unix_seconds": [0, 3600],
            "production_types": [
                {"name": "Load forecast", "data": [99, 99]},
                {"name": "Load", "data": [1, 2]},
            ],
        }
        self.assertEqual(MODEL["decode_source"](json.dumps(payload).encode()).values, (1, 2))
        payload["license"] = "unknown"
        with self.assertRaises(ValueError):
            MODEL["decode_source"](json.dumps(payload).encode())

    def test_overlap_fails(self) -> None:
        hour = MODEL["normalize_hourly"]([0, 3600], [1, 2])
        with self.assertRaises(ValueError):
            MODEL["add_series"]({0: 8.0}, hour)

    def test_changed_materialisation_fails_before_parse(self) -> None:
        contract_path = STUDY / "raw-contract.json"
        contract = json.loads(contract_path.read_text())
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            path = workspace / contract["target"] / "raw/ec/ec_power_fr_2016.json"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"not the pinned source")
            with self.assertRaisesRegex(ValueError, "source identity mismatch"):
                MODEL["load_materialised_panel"](contract_path, workspace)

    def test_contract_matches_reviewed_audit(self) -> None:
        contract = json.loads((STUDY / "raw-contract.json").read_text())
        audit = json.loads((STUDY / "source-audit.json").read_text())
        self.assertEqual(contract["commit"], audit["registry_commit"])
        self.assertEqual(len(contract["files"]), 40)
        by_sha = {item["sha256"]: item["bytes"] for item in contract["files"]}
        self.assertEqual(len(by_sha), 40)
        self.assertEqual(by_sha, {item["sha256"]: item["bytes"] for item in audit["files"]})
        self.assertEqual(sum(by_sha.values()), audit["input_bytes"])


if __name__ == "__main__":
    unittest.main()
