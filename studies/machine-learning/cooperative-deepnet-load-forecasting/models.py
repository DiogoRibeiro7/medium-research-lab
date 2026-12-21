"""Co-DeepNet-inspired temporal CNNs with explicit cooperative training.

History is already scaled by training-only country scales and has layout
(batch, 168 hours, 4 countries). Calendar is (batch, 4). Targets and model
outputs have layout (batch, 24 hours, 4 countries), in the same fixed order.
The model is deliberately independent of the dataset and data platform.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal, NamedTuple, cast

import torch
from torch import Tensor, nn
from torch.nn import functional as F
from torch.optim import Optimizer

HISTORY = 168
HORIZON = 24
COUNTRIES = 4
CALENDAR = 4
Mode = Literal["single", "independent", "alternating-zero", "cooperative", "joint-fusion"]
PairMode = Literal["independent", "alternating-zero", "cooperative", "joint-fusion"]


@dataclass(frozen=True)
class CNNConfig:
    """Fixed temporal geometry and configurable network widths."""

    width: int = 16
    embedding: int = 32
    head_width: int = 64

    def __post_init__(self) -> None:
        if min(self.width, self.embedding, self.head_width) < 1:
            raise ValueError("all network widths must be positive")


def _check_inputs(history: Tensor, calendar: Tensor) -> None:
    if history.ndim != 3 or tuple(history.shape[1:]) != (HISTORY, COUNTRIES):
        raise ValueError("history must have shape (batch, 168, 4)")
    if calendar.ndim != 2 or tuple(calendar.shape) != (history.shape[0], CALENDAR):
        raise ValueError("calendar must have shape (batch, 4)")
    if history.shape[0] == 0:
        raise ValueError("empty batches are not supported")
    if history.device != calendar.device or history.dtype != calendar.dtype:
        raise ValueError("history and calendar must use the same device and dtype")


def _check_target(history: Tensor, target: Tensor) -> None:
    if tuple(target.shape) != (history.shape[0], HORIZON, COUNTRIES):
        raise ValueError("target must have shape (batch, 24, 4)")
    if target.device != history.device or target.dtype != history.dtype:
        raise ValueError("target must use the history device and dtype")


class Encoder(nn.Module):
    """Three temporal convolutions; 21 ordered eight-hour pools preserve phase."""

    def __init__(self, config: CNNConfig) -> None:
        super().__init__()
        w = config.width
        self.convolutions = nn.Sequential(
            nn.Conv1d(COUNTRIES, w, kernel_size=5, padding=2, dilation=1),
            nn.GELU(),
            nn.Conv1d(w, w, kernel_size=5, padding=4, dilation=2),
            nn.GELU(),
            nn.Conv1d(w, w, kernel_size=5, padding=8, dilation=4),
            nn.GELU(),
            nn.AdaptiveAvgPool1d(21),
            nn.Flatten(start_dim=1),
            nn.Linear(w * 21, config.embedding),
            nn.GELU(),
        )

    def forward(self, history: Tensor) -> Tensor:
        # Conv1d sees the time axis, not the country axis.
        return cast(Tensor, self.convolutions(history.transpose(1, 2)))


class Member(nn.Module):
    """One encoder and a shape-matched direct-regression head.

    Zero-transfer controls reserve the same partner-input dimensions. Their
    unused weights are counted and reported, not treated as effective capacity.
    """

    def __init__(self, config: CNNConfig) -> None:
        super().__init__()
        self.encoder = Encoder(config)
        self.head = nn.Sequential(
            nn.Linear(2 * config.embedding + CALENDAR, config.head_width),
            nn.GELU(),
            nn.Linear(config.head_width, HORIZON * COUNTRIES),
        )

    def regress(self, own: Tensor, partner: Tensor, calendar: Tensor) -> Tensor:
        combined = torch.cat((own, partner, calendar), dim=1)
        return cast(Tensor, self.head(combined)).reshape(-1, HORIZON, COUNTRIES)

    def forward(self, history: Tensor, calendar: Tensor) -> Tensor:
        _check_inputs(history, calendar)
        own = cast(Tensor, self.encoder(history))
        return self.regress(own, torch.zeros_like(own), calendar)


class Pair(nn.Module):
    """Two separate members with a named feature-transfer policy."""

    def __init__(self, config: CNNConfig, mode: PairMode) -> None:
        super().__init__()
        if mode not in ("independent", "alternating-zero", "cooperative", "joint-fusion"):
            raise ValueError("unknown pair mode")
        self.mode = mode
        self.first = Member(config)
        self.second = Member(config)

    def member(self, index: int) -> Member:
        if index == 0:
            return self.first
        if index == 1:
            return self.second
        raise ValueError("member index must be 0 or 1")

    @property
    def exchanges_features(self) -> bool:
        return self.mode in ("cooperative", "joint-fusion")

    def predictions(self, history: Tensor, calendar: Tensor) -> tuple[Tensor, Tensor]:
        """Both head outputs, used for joint training or ensemble inference."""
        _check_inputs(history, calendar)
        left = cast(Tensor, self.first.encoder(history))
        right = cast(Tensor, self.second.encoder(history))
        left_partner = right if self.exchanges_features else torch.zeros_like(left)
        right_partner = left if self.exchanges_features else torch.zeros_like(right)
        return (
            self.first.regress(left, left_partner, calendar),
            self.second.regress(right, right_partner, calendar),
        )

    def forward(self, history: Tensor, calendar: Tensor) -> Tensor:
        left, right = self.predictions(history, calendar)
        return (left + right) / 2

    def activate(self, index: int) -> None:
        """Freeze the inactive branch, including any future stateful layers."""
        self.member(index)  # Validate the index before changing modes.
        if self.mode == "joint-fusion":
            raise ValueError("joint-fusion uses the separate joint update")
        self.train()
        for i in (0, 1):
            branch = self.member(i)
            branch.train(i == index)
            branch.requires_grad_(i == index)
        # Clear stale gradients on both members before a role change.
        self.zero_grad(set_to_none=True)

    def active_prediction(self, index: int, history: Tensor, calendar: Tensor) -> Tensor:
        """Forward pass for a single-member update with no partner gradients."""
        _check_inputs(history, calendar)
        if self.mode == "joint-fusion":
            raise ValueError("joint-fusion uses the separate joint update")
        active = self.member(index)
        inactive = self.member(1 - index)
        if not active.training or inactive.training or any(
            parameter.requires_grad for parameter in inactive.parameters()
        ):
            raise RuntimeError("activate the intended member before its training forward")
        own = cast(Tensor, active.encoder(history))
        if self.mode == "cooperative":
            # Recompute the same input's partner representation; never use labels,
            # a different forecast origin, or an unfinished training graph.
            with torch.no_grad():
                partner = cast(Tensor, inactive.encoder(history))
        else:
            partner = torch.zeros_like(own)
        return active.regress(own, partner, calendar)


def seeded_pair(config: CNNConfig, mode: PairMode, seed: int) -> Pair:
    """Paired initialization across treatment and control, independent within a pair."""
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        return Pair(config, mode)


def seeded_single(config: CNNConfig, seed: int) -> Member:
    """Match the first member's initialization at equal widths and seed."""
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        return Member(config)


def parameter_count(model: nn.Module) -> int:
    """Total allocated parameters, including zeroed partner-input weights."""
    return sum(parameter.numel() for parameter in model.parameters())


def _check_optimizer(optimizer: Optimizer, module: nn.Module) -> None:
    """Reject missing, duplicate or wrong-member optimizer parameters."""
    expected = {id(parameter) for parameter in module.parameters()}
    params = [id(p) for group in optimizer.param_groups for p in group["params"]]
    if set(params) != expected or len(params) != len(expected):
        raise ValueError("optimizer must own exactly the parameters of the intended module")


def single_update(
    model: Member, optimizer: Optimizer, history: Tensor, calendar: Tensor, target: Tensor
) -> float:
    """One gradient step on normalized MSE for the single-CNN benchmark."""
    _check_inputs(history, calendar)
    _check_target(history, target)
    _check_optimizer(optimizer, model)
    model.train()
    model.requires_grad_(True)
    optimizer.zero_grad(set_to_none=True)
    loss = F.mse_loss(cast(Tensor, model(history, calendar)), target)
    if not torch.isfinite(loss).item():
        raise ValueError("training loss is not finite")
    torch.autograd.backward(loss)
    optimizer.step()
    return float(loss.detach().item())


def member_update(
    model: Pair,
    index: int,
    optimizer: Optimizer,
    history: Tensor,
    calendar: Tensor,
    target: Tensor,
) -> float:
    """Update only the named branch; partner gradients and weights stay untouched."""
    _check_inputs(history, calendar)
    _check_target(history, target)
    _check_optimizer(optimizer, model.member(index))
    model.activate(index)
    prediction = model.active_prediction(index, history, calendar)
    loss = F.mse_loss(prediction, target)
    if not torch.isfinite(loss).item():
        raise ValueError("training loss is not finite")
    torch.autograd.backward(loss)
    optimizer.step()
    return float(loss.detach().item())


def joint_update(
    model: Pair, optimizer: Optimizer, history: Tensor, calendar: Tensor, target: Tensor
) -> float:
    """Joint-fusion control: update both encoders and heads exactly once."""
    if model.mode != "joint-fusion":
        raise ValueError("joint update is reserved for joint-fusion")
    _check_inputs(history, calendar)
    _check_target(history, target)
    _check_optimizer(optimizer, model)
    model.train()
    model.requires_grad_(True)
    optimizer.zero_grad(set_to_none=True)
    left, right = model.predictions(history, calendar)
    # Summing the two separate head losses matches each head's gradient scale
    # to the isolated loss; both partner paths also contribute encoder gradients.
    loss = F.mse_loss(left, target) + F.mse_loss(right, target)
    if not torch.isfinite(loss).item():
        raise ValueError("training loss is not finite")
    torch.autograd.backward(loss)
    optimizer.step()
    return float(loss.detach().item()) / 2


class EpochPlan(NamedTuple):
    """Which members update, and the common data-permutation epoch index."""

    data_epoch: int
    members: tuple[int, ...]


def training_plan(mode: Mode, epochs_per_member: int, block_epochs: int) -> tuple[EpochPlan, ...]:
    """Allocate exactly the same active epochs per member, including partial blocks.

    Independent/joint methods use both members in every data epoch. Alternating
    methods traverse identical per-member permutations in alternating blocks.
    Single uses one member; its wider and/or longer compute-match is separate.
    """
    if epochs_per_member < 1 or block_epochs < 1:
        raise ValueError("epoch counts must be positive")
    if mode == "single":
        return tuple(EpochPlan(epoch, (0,)) for epoch in range(epochs_per_member))
    if mode in ("independent", "joint-fusion"):
        return tuple(EpochPlan(epoch, (0, 1)) for epoch in range(epochs_per_member))
    if mode not in ("cooperative", "alternating-zero"):
        raise ValueError("unknown training mode")
    return tuple(
        EpochPlan(epoch, (member,))
        for start in range(0, epochs_per_member, block_epochs)
        for member in (0, 1)
        for epoch in range(start, min(start + block_epochs, epochs_per_member))
    )


def batch_permutation(n: int, seed: int, data_epoch: int) -> Tensor:
    """Derive a deterministic CPU permutation without changing global RNG."""
    if n < 1 or data_epoch < 0:
        raise ValueError("nonempty population and nonnegative data epoch required")
    generator = torch.Generator(device="cpu")
    # Hash both indices: adjacent seed/epoch pairs must not collide as they
    # would under the simpler seed + epoch rule.
    pair = hashlib.sha256(f"{seed}:{data_epoch}".encode("ascii")).digest()
    generator.manual_seed(int.from_bytes(pair[:8], byteorder="big"))
    return torch.randperm(n, generator=generator)
