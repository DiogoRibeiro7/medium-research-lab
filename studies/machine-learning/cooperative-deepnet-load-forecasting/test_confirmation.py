"""Offline checks for frozen confirmation and paired calendar-block uncertainty."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import torch
from confirmation import (
    METHODS,
    STUDY,
    ArraySplit,
    diagnostics,
    fit_forecast,
    read_freeze,
    settings_for,
)
from confirmation_analysis import analyze, block_bootstrap, calendar_losses
from models import CNNConfig, Mode
from test_training import synthetic_data
from training import Settings, fit_validation


class ConfirmationTests(unittest.TestCase):
    def setUp(self) -> None:
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)

    def test_exact_training_loop_equivalence(self) -> None:
        data = synthetic_data()
        config = CNNConfig(width=4, embedding=8, head_width=12)
        settings = Settings(epochs=2, block_epochs=1, batch_size=3, learning_rate=0.001)
        modes: tuple[Mode, ...] = (
            "single",
            "independent",
            "alternating-zero",
            "cooperative",
            "joint-fusion",
        )
        for mode in modes:
            old = fit_validation(data, config, mode, 11, settings, "check")
            record, prediction = fit_forecast(
                data.train, data.validation, data.scales, config, mode, 11, settings, "check"
            )
            daily, _ = diagnostics(prediction, data.validation, data.scales)
            self.assertEqual(record["prediction_sha256"], old.prediction_sha256)
            self.assertEqual(record["member_updates"], old.member_updates)
            self.assertEqual(record["nmae"], old.validation_mae)
            self.assertAlmostEqual(float(daily.mean()), old.validation_mae, places=14)

    def test_numpy_transport_preserves_split(self) -> None:
        split = synthetic_data().train
        restored = ArraySplit.from_tensors(split).tensors()
        self.assertEqual(restored.origins, split.origins)
        self.assertTrue(torch.equal(restored.history, split.history))
        self.assertTrue(torch.equal(restored.calendar, split.calendar))
        self.assertTrue(torch.equal(restored.target, split.target))
        np.testing.assert_array_equal(restored.actual_mw, split.actual_mw)

    def test_freeze_configurations(self) -> None:
        plan = read_freeze()
        for label in METHODS:
            config, mode, settings = settings_for(plan, label)
            self.assertEqual(config.width, 47 if label == "wide-single" else 24)
            self.assertEqual(settings.epochs, 14 if label == "compute-matched-independent" else 10)
            self.assertEqual(settings.batch_size, 64)
            self.assertEqual(settings.block_epochs, 1)
            if label == "wide-single":
                self.assertEqual(mode, "single")
            elif label == "compute-matched-independent":
                self.assertEqual(mode, "independent")
            else:
                self.assertEqual(mode, label)

    def test_calendar_retains_gap_and_rejects_bad_rows(self) -> None:
        start, stop = date(2024, 1, 1), date(2024, 1, 6)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "loss.csv"
            path.write_text("origin_utc,a,b\n2024-01-01,0.1,0.2\n2024-01-04,0.3,0.4\n")
            values, mask = calendar_losses(path, ("a", "b"), start, stop)
            self.assertEqual(mask.tolist(), [True, False, False, True, False])
            self.assertTrue(np.isnan(values[1:3]).all())
            np.testing.assert_array_equal(values[mask], [[0.1, 0.2], [0.3, 0.4]])
            for bad in (
                "2024-01-01,0.3,0.4",
                "2024-01-02,0.3,-1",
                "2024-01-04,nan,0.4",
                "2024-01-06,0.3,0.4",
            ):
                path.write_text("origin_utc,a,b\n2024-01-01,0.1,0.2\n" + bad + "\n")
                with self.assertRaises(ValueError):
                    calendar_losses(path, ("a", "b"), start, stop)

    def test_bootstrap_full_calendar_and_joint_draws(self) -> None:
        first = np.arange(24, dtype=np.float64)
        values = np.column_stack((first, 2 * first + 1))
        eligible = np.ones(24, dtype=np.bool_)
        eligible[3:9] = False
        values[~eligible] = np.nan
        result = block_bootstrap(values, eligible, 5, 200, 19, (2.5, 97.5))
        self.assertEqual(result, block_bootstrap(values, eligible, 5, 200, 19, (2.5, 97.5)))
        min_count = result["eligible_draw_count_min"]
        self.assertIsInstance(min_count, int)
        assert isinstance(min_count, int)
        self.assertLess(min_count, 24)
        intervals = result["intervals"]
        if not isinstance(intervals, list):
            self.fail("unexpected interval format")
        self.assertAlmostEqual(intervals[1]["lower"], 2 * intervals[0]["lower"] + 1)
        self.assertAlmostEqual(intervals[1]["upper"], 2 * intervals[0]["upper"] + 1)
        full = block_bootstrap(values, eligible, 24, 5, 19, (2.5, 97.5))
        self.assertEqual(full["eligible_draw_count_min"], 18)
        self.assertEqual(full["eligible_draw_count_max"], 18)
        full_intervals = full["intervals"]
        if not isinstance(full_intervals, list):
            self.fail("unexpected interval format")
        self.assertAlmostEqual(full_intervals[0]["lower"], first[eligible].mean())

    def test_committed_confirmation_report_reconstructs(self) -> None:
        evidence = STUDY / "evidence" / "confirmation"
        expected = json.loads((STUDY / "confirmation-results.json").read_bytes())
        self.assertEqual(expected, analyze(evidence, read_freeze()))
        self.assertEqual(expected["model_runs"], 70)
        self.assertTrue(expected["holdout_scored"])
        self.assertEqual(expected["metadata"]["test"]["complete_days"], 705)
        self.assertEqual(expected["metadata"]["test"]["rejected_days"], 26)
        self.assertEqual(len(expected["contrasts"]["independent"]["seed_differences"]), 10)


if __name__ == "__main__":
    unittest.main()
