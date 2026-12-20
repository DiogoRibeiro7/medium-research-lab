"""Offline synthetic contracts for validation-only training and budget accounting."""

from __future__ import annotations

import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch
from baselines import timestamp
from models import CNNConfig, Mode
from training import (
    Prepared,
    Run,
    Settings,
    Tensors,
    approx_training_macs,
    compute_match_epochs,
    fit_validation,
    matching_single_width,
    prepare,
    select_candidate,
)
from verify_replay import numeric_difference, verify
from windows import COUNTRIES, HOUR


def synthetic_data() -> Prepared:
    generator = torch.Generator().manual_seed(29)
    scales = np.asarray([10.0, 20.0, 30.0, 40.0], dtype=np.float64)

    def split(count: int, first: int) -> Tensors:
        history = torch.rand(count, 168, 4, generator=generator)
        calendar = torch.rand(count, 4, generator=generator)
        target = torch.rand(count, 24, 4, generator=generator)
        return Tensors(
            tuple(range(first, first + count)),
            history,
            calendar,
            target,
            target.double().numpy() * scales,
        )

    return Prepared(split(5, 0), split(3, 10), scales, 0, 0)


class TrainingTests(unittest.TestCase):
    def setUp(self) -> None:
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)

    def test_prepare_uses_only_train_and_validation(self) -> None:
        # Distinct sparse weeks create isolated complete origins in each split.
        # Holdout is deliberately given an extreme value; it must not enter tensors.
        panel: dict[str, dict[int, float | None]] = {c: {} for c in COUNTRIES}
        for year, value in ((2018, 10.0), (2023, 20.0), (2025, 1_000_000.0)):
            origin = timestamp(year) + 10 * 24 * HOUR
            for index, country in enumerate(COUNTRIES):
                panel[country].update(
                    {
                        t: value * (index + 1)
                        for t in range(origin - 168 * HOUR, origin + 24 * HOUR, HOUR)
                    }
                )
        import training
        from baselines import split_days

        with patch.object(training, "split_days", wraps=split_days) as calls:
            initial = prepare(panel)
        self.assertEqual(
            [(call.args[1], call.args[2]) for call in calls.call_args_list],
            [(2016, 2022), (2022, 2024)],
        )
        self.assertEqual(initial.scales.tolist(), [10.0, 20.0, 30.0, 40.0])
        self.assertEqual(len(initial.train), 1)
        self.assertEqual(len(initial.validation), 1)
        self.assertTrue(torch.all(initial.train.target == 1).item())
        self.assertTrue(torch.all(initial.validation.target == 2).item())

    def test_equal_budgets_and_real_zero_control(self) -> None:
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
        runs = {mode: fit_validation(data, config, mode, 11, settings, "tuning") for mode in modes}
        for mode, run in runs.items():
            n_members = 1 if mode == "single" else 2
            self.assertEqual(run.member_updates, (4,) * n_members)
            self.assertEqual(run.training_examples_per_member, (10,) * n_members)
            self.assertEqual(run.optimizer_calls, 4 if mode in ("single", "joint-fusion") else 8)
            self.assertTrue(np.isfinite(run.validation_mae))
            self.assertEqual(len(run.prediction_sha256), 64)
        self.assertEqual(
            runs["independent"].prediction_sha256, runs["alternating-zero"].prediction_sha256
        )
        self.assertEqual(runs["cooperative"].encoder_forward_examples, 40)
        self.assertEqual(runs["independent"].encoder_forward_examples, 20)
        self.assertGreater(
            runs["cooperative"].approx_training_macs, runs["independent"].approx_training_macs
        )
        repeated = fit_validation(data, config, "cooperative", 11, settings, "tuning")
        self.assertEqual(repeated.prediction_sha256, runs["cooperative"].prediction_sha256)

    def test_replay_structure_and_numeric_comparison(self) -> None:
        self.assertAlmostEqual(
            numeric_difference({"a": [1.0, False]}, {"a": [1.0001, False]}), 0.0001
        )
        for actual in ({"b": 1.0}, {"a": float("nan")}, {"a": True}):
            with self.assertRaises(ValueError):
                numeric_difference({"a": 1.0}, actual)

    def test_committed_data_replay_receipts(self) -> None:
        study = Path(__file__).resolve().parent
        evidence = study / "evidence"
        baseline = evidence / "baseline-replay.json"
        verified = verify(
            evidence / "sdk-registry-receipt.json",
            evidence / "sdk-cache-receipt.json",
            baseline,
            baseline,
        )
        self.assertEqual(verified, json.loads((study / "data-replay.json").read_bytes()))

    def test_committed_validation_and_confirmation_freeze(self) -> None:
        study = Path(__file__).resolve().parent
        payload = (study / "validation-results.json").read_bytes()
        result = json.loads(payload)
        plan = json.loads((study / "validation-plan.json").read_bytes())
        freeze = json.loads((study / "confirmation-plan.json").read_bytes())
        self.assertFalse(result["holdout_scored"])
        self.assertEqual(freeze["validation_evidence_sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(
            result["plan_sha256"],
            hashlib.sha256((study / "validation-plan.json").read_bytes()).hexdigest(),
        )
        self.assertEqual(
            result["raw_contract_sha256"],
            hashlib.sha256((study / "raw-contract.json").read_bytes()).hexdigest(),
        )
        for name, digest in result["implementation_sha256"].items():
            self.assertEqual(hashlib.sha256((study / name).read_bytes()).hexdigest(), digest)
        runs = [Run(**row) for row in result["runs"]]
        self.assertEqual(len(runs), 28)
        self.assertEqual(
            len({(r.label, r.mode, r.width, r.seed, r.block_epochs) for r in runs}), 28
        )
        chosen, table = select_candidate(
            runs,
            tuple(plan["width_candidates"]),
            tuple(plan["block_epoch_candidates"]),
            tuple(plan["tuning_seeds"]),
        )
        self.assertEqual(chosen, (freeze["config"]["width"], freeze["config"]["block_epochs"]))
        self.assertEqual(table, result["selected"]["selection_candidates"])
        self.assertEqual(freeze["seeds"], list(range(10)))
        for run in runs:
            expected = 31 * run.epochs
            self.assertTrue(all(u == expected for u in run.member_updates))

    def test_compute_matching_and_selection(self) -> None:
        config = CNNConfig()
        extra = compute_match_epochs(config, 10)
        self.assertGreater(extra, 10)
        target = approx_training_macs(config, "cooperative", 10)
        self.assertGreaterEqual(approx_training_macs(config, "independent", extra), target)
        self.assertLess(approx_training_macs(config, "independent", extra - 1), target)
        self.assertEqual(matching_single_width(config), 36)
        data = synthetic_data()
        tiny = CNNConfig(width=4, embedding=8, head_width=12)
        run = fit_validation(data, tiny, "independent", 0, Settings(1, 1, 5, 0.001), "tuning")
        rows = [
            replace(run, width=w, seed=s, validation_mae=0.05) for w in (16, 24) for s in (100, 101)
        ]
        rows.extend(
            replace(
                run,
                mode="cooperative",
                width=w,
                block_epochs=b,
                seed=s,
                validation_mae=0.03 if (w, b) == (24, 4) else 0.04,
            )
            for w in (16, 24)
            for b in (1, 4)
            for s in (100, 101)
        )
        selected, candidates = select_candidate(rows, (16, 24), (1, 4), (100, 101))
        self.assertEqual(selected, (24, 4))
        self.assertEqual(len(candidates), 4)
        with self.assertRaises(ValueError):
            select_candidate(rows[:-1], (16, 24), (1, 4), (100, 101))


if __name__ == "__main__":
    unittest.main()
