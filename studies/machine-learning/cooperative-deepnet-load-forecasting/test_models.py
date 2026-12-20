"""Required CPU PyTorch tests; run explicitly in the optional locked CNN scope."""

from __future__ import annotations

import unittest

import torch
from models import (
    CNNConfig,
    Mode,
    PairMode,
    batch_permutation,
    joint_update,
    member_update,
    parameter_count,
    seeded_pair,
    seeded_single,
    single_update,
    training_plan,
)
from torch import Tensor, nn
from torch.optim import Adam


def snapshot(module: nn.Module) -> dict[str, Tensor]:
    """Include buffers as well as parameters when testing branch isolation."""
    return {name: value.detach().clone() for name, value in module.state_dict().items()}


def same_state(before: dict[str, Tensor], module: nn.Module) -> bool:
    after = module.state_dict()
    return before.keys() == after.keys() and all(
        torch.equal(before[name], after[name]) for name in before
    )


class CooperativeTests(unittest.TestCase):
    def setUp(self) -> None:
        torch.set_num_threads(1)
        torch.use_deterministic_algorithms(True)
        generator = torch.Generator().manual_seed(7)
        self.x = torch.rand(3, 168, 4, generator=generator)
        self.calendar = torch.rand(3, 4, generator=generator)
        self.y = torch.rand(3, 24, 4, generator=generator)
        self.config = CNNConfig(width=4, embedding=8, head_width=12)

    def test_shape_ensemble_and_paired_initialization(self) -> None:
        model = seeded_pair(self.config, "cooperative", 0)
        control = seeded_pair(self.config, "independent", 0)
        single = seeded_single(self.config, 0)
        self.assertTrue(same_state(snapshot(model), control))
        self.assertTrue(same_state(snapshot(model.first), single))
        self.assertFalse(same_state(snapshot(model.first), model.second))
        self.assertEqual(parameter_count(model), parameter_count(control))
        self.assertEqual(parameter_count(model), 2 * parameter_count(single))
        model.eval()
        with torch.no_grad():
            a, b = model.predictions(self.x, self.calendar)
            out = model(self.x, self.calendar)
        self.assertEqual(tuple(out.shape), (3, 24, 4))
        self.assertTrue(torch.equal(out, (a + b) / 2))
        with self.assertRaises(ValueError):
            model(self.x[:, :167], self.calendar)

    def test_inactive_weights_buffers_and_gradients_then_swap(self) -> None:
        model = seeded_pair(self.config, "cooperative", 2)
        first = Adam(model.first.parameters(), lr=0.01)
        second = Adam(model.second.parameters(), lr=0.01)
        a, b = snapshot(model.first), snapshot(model.second)
        modes: list[tuple[bool, bool]] = []

        def observe(module: nn.Module, _input: tuple[Tensor, ...]) -> None:
            modes.append((module.training, torch.is_grad_enabled()))

        hook = model.second.encoder.register_forward_pre_hook(observe)
        try:
            self.assertGreater(member_update(model, 0, first, self.x, self.calendar, self.y), 0)
        finally:
            hook.remove()
        self.assertEqual(modes, [(False, False)])
        self.assertFalse(same_state(a, model.first))
        self.assertTrue(same_state(b, model.second))
        self.assertFalse(second.state)
        self.assertTrue(all(p.grad is None for p in model.second.parameters()))
        self.assertTrue(any(p.grad is not None for p in model.first.parameters()))
        a = snapshot(model.first)
        optimizer_before = {
            (id(parameter), key): value.detach().clone()
            for parameter, state in first.state.items()
            for key, value in state.items()
            if isinstance(value, Tensor)
        }
        member_update(model, 1, second, self.x, self.calendar, self.y)
        for parameter, state in first.state.items():
            for key, value in state.items():
                if isinstance(value, Tensor):
                    self.assertTrue(torch.equal(optimizer_before[id(parameter), key], value))
        self.assertTrue(same_state(a, model.first))
        self.assertFalse(same_state(b, model.second))
        self.assertTrue(all(p.grad is None for p in model.first.parameters()))
        self.assertTrue(all(p.requires_grad for p in model.second.parameters()))

    def test_same_sample_partner_features_and_zero_transfer_ablation(self) -> None:
        cooperative = seeded_pair(self.config, "cooperative", 3)
        zero = seeded_pair(self.config, "alternating-zero", 3)
        independent = seeded_pair(self.config, "independent", 3)
        cooperative.activate(0)
        zero.activate(0)
        independent.activate(0)
        seen: list[Tensor] = []

        def capture(_module: nn.Module, inputs: tuple[Tensor, ...]) -> None:
            seen.append(inputs[0].detach().clone())

        hook = cooperative.second.encoder.register_forward_pre_hook(capture)
        try:
            a = cooperative.active_prediction(0, self.x, self.calendar).detach().clone()
        finally:
            hook.remove()
        self.assertEqual(len(seen), 1)
        self.assertTrue(torch.equal(seen[0], self.x))
        b = zero.active_prediction(0, self.x, self.calendar).detach().clone()
        self.assertTrue(torch.equal(b, independent.active_prediction(0, self.x, self.calendar)))
        # Only the partner representation is perturbed.
        with torch.no_grad():
            for model in (cooperative, zero, independent):
                for parameter in model.second.encoder.parameters():
                    parameter.add_(1)
        self.assertFalse(torch.equal(a, cooperative.active_prediction(0, self.x, self.calendar)))
        self.assertTrue(torch.equal(b, zero.active_prediction(0, self.x, self.calendar)))
        self.assertTrue(torch.equal(b, independent.active_prediction(0, self.x, self.calendar)))

    def test_joint_and_single_updates_and_invalid_optimizer(self) -> None:
        joint = seeded_pair(self.config, "joint-fusion", 4)
        optimizer = Adam(joint.parameters(), lr=0.01)
        a, b = snapshot(joint.first), snapshot(joint.second)
        self.assertGreater(joint_update(joint, optimizer, self.x, self.calendar, self.y), 0)
        self.assertFalse(same_state(a, joint.first))
        self.assertFalse(same_state(b, joint.second))
        self.assertTrue(all(p.grad is not None for p in joint.parameters()))
        model = seeded_pair(self.config, "cooperative", 4)
        with self.assertRaises(ValueError):
            member_update(model, 0, Adam(model.parameters()), self.x, self.calendar, self.y)
        with self.assertRaises(ValueError):
            member_update(
                model, 0, Adam(model.first.parameters()), self.x, self.calendar, self.y[:, :1]
            )
        single = seeded_single(self.config, 4)
        before = snapshot(single)
        single_update(single, Adam(single.parameters()), self.x, self.calendar, self.y)
        self.assertFalse(same_state(before, single))

    def test_matched_schedule_and_deterministic_batch_permutations(self) -> None:
        modes: tuple[Mode, ...] = ("independent", "alternating-zero", "cooperative", "joint-fusion")
        for mode in modes:
            plan = training_plan(mode, epochs_per_member=5, block_epochs=2)
            for member in (0, 1):
                self.assertEqual(
                    [p.data_epoch for p in plan if member in p.members], list(range(5))
                )
        blocks = training_plan("cooperative", 5, 2)
        self.assertEqual([p.members for p in blocks], [(0,), (0,), (1,), (1,)] * 2 + [(0,), (1,)])
        self.assertEqual(len(training_plan("single", 5, 2)), 5)
        seed_state = torch.random.get_rng_state().clone()
        a = batch_permutation(30, 42, 3)
        self.assertTrue(torch.equal(a, batch_permutation(30, 42, 3)))
        self.assertFalse(torch.equal(a, batch_permutation(30, 42, 4)))
        self.assertFalse(torch.equal(a, batch_permutation(30, 43, 2)))
        self.assertEqual(sorted(a.tolist()), list(range(30)))
        self.assertTrue(torch.equal(seed_state, torch.random.get_rng_state()))
        with self.assertRaises(ValueError):
            training_plan("cooperative", 0, 2)

    def test_independent_and_zero_transfer_match_at_equal_updates(self) -> None:
        def fit(mode: PairMode) -> dict[str, Tensor]:
            model = seeded_pair(self.config, mode, 11)
            optimizers = (Adam(model.first.parameters()), Adam(model.second.parameters()))
            for epoch in training_plan(mode, 3, 2):
                order = batch_permutation(len(self.x), 11, epoch.data_epoch)
                for index in epoch.members:
                    member_update(
                        model,
                        index,
                        optimizers[index],
                        self.x[order],
                        self.calendar[order],
                        self.y[order],
                    )
            return snapshot(model)

        independent = fit("independent")
        zero = fit("alternating-zero")
        self.assertTrue(all(torch.equal(independent[name], zero[name]) for name in independent))

    def test_nonfinite_loss_fails_without_updating_weights(self) -> None:
        model = seeded_pair(self.config, "cooperative", 5)
        before = snapshot(model)
        bad = self.y.clone()
        bad[0, 0, 0] = float("nan")
        with self.assertRaisesRegex(ValueError, "loss is not finite"):
            member_update(model, 0, Adam(model.first.parameters()), self.x, self.calendar, bad)
        self.assertTrue(same_state(before, model))

    def test_short_repeated_training_is_bitwise_reproducible(self) -> None:
        def run() -> dict[str, Tensor]:
            model = seeded_pair(self.config, "cooperative", 9)
            optimizers = (Adam(model.first.parameters()), Adam(model.second.parameters()))
            for epoch in training_plan("cooperative", 2, 1):
                order = batch_permutation(len(self.x), 9, epoch.data_epoch)
                index = epoch.members[0]
                member_update(
                    model,
                    index,
                    optimizers[index],
                    self.x[order],
                    self.calendar[order],
                    self.y[order],
                )
            return snapshot(model)

        first, second = run(), run()
        self.assertTrue(all(torch.equal(first[name], second[name]) for name in first))


if __name__ == "__main__":
    unittest.main()
