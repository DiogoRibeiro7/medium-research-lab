"""Synthetic, offline checks of the TCWall model and its verified input boundary."""

import csv
import hashlib
import importlib.util
import io
import socket
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy.optimize")
STUDY = Path(__file__).resolve().parents[1] / "studies/energy/neural-stencil-heat-transfer"
_spec = importlib.util.spec_from_file_location("tcwall_study", STUDY / "analysis.py")
assert _spec is not None and _spec.loader is not None
study = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = study
_spec.loader.exec_module(study)


def test_neural_flux_is_reciprocal_and_passive() -> None:
    weights = np.array([0.3, -0.2, 0.8, 0.9, 0.2, -0.4, 0.2, 0.1])
    for left, right in ((10.0, 20.0), (20.0, 10.0), (20.0, 20.0)):
        q = study.flux(left, right, 2.0, weights)
        assert q == pytest.approx(-study.flux(right, left, 2.0, weights))
        assert q * (left - right) >= 0
        if left == right:
            assert q == 0


def test_classical_model_is_nested_and_energy_is_conserved() -> None:
    parameters = np.r_[np.log([2.0, 0.5, 2.0, 100_000.0, 50_000.0]), 18.0, 16.0]
    forcing = np.tile([20.0, 12.0], (12, 1))
    expected = study.simulate(parameters, forcing, interval_seconds=300, substeps=5)
    actual = study.simulate(
        np.r_[parameters, np.zeros(8)], forcing, interval_seconds=300, substeps=5
    )
    np.testing.assert_array_equal(expected, actual)
    x, y = study.energy_step(18.0, 16.0, 100_000.0, 50_000.0, 4.0, 1.0, 8.0, 60.0)
    assert 100_000.0 * (x - 18.0) + 50_000.0 * (y - 16.0) == pytest.approx(60.0 * (4.0 - 8.0))


def test_uniform_temperature_equilibrium() -> None:
    parameters = np.r_[np.log([2.0, 0.5, 2.0, 100_000.0, 50_000.0]), 18.0, 18.0, np.full(8, 0.2)]
    forcing = np.tile([18.0, 18.0], (24, 1))
    prediction = study.simulate(parameters, forcing, interval_seconds=300, substeps=5)
    np.testing.assert_array_equal(prediction[:, :2], np.zeros((24, 2)))
    np.testing.assert_array_equal(prediction[:, 2:], np.full((24, 2), 18.0))


def test_known_classical_parameters_at_zero_residual() -> None:
    parameters = np.r_[np.log([6.0, 0.4, 6.0, 100_000.0, 50_000.0]), 18.5, 14.0]
    forcing = np.column_stack((np.linspace(19.0, 20.0, 48), np.linspace(13.0, 15.0, 48)))
    observed = study.simulate(parameters, forcing, interval_seconds=300, substeps=5)[:, :2]
    fitted, info = study.fit(forcing, observed, study.Design())
    assert info["converged"] is True
    assert info["cost"] == pytest.approx(0.0, abs=1e-10)
    np.testing.assert_allclose(fitted, parameters)


def test_split_does_not_pass_test_flux_to_estimator(monkeypatch: pytest.MonkeyPatch) -> None:
    design = study.Design(training_rows=48, period_rows=24)
    forcing = np.tile([20.0, 13.0], (72, 1))
    observed = np.column_stack((np.arange(72.0), -np.arange(72.0)))
    calls: list[int] = []

    def fake_fit(*args: object, **kwargs: object) -> tuple[object, dict[str, object]]:
        train_forcing, train_obs, _ = args
        np.testing.assert_array_equal(train_forcing, forcing[:48])
        np.testing.assert_array_equal(train_obs, observed[:48])
        calls.append(1)
        parameters = np.r_[np.log([2.0, 0.5, 2.0, 100_000.0, 50_000.0]), 18.0, 16.0]
        if kwargs.get("initial") is not None:
            parameters = np.r_[parameters, np.zeros(8)]
        return parameters, {"converged": True}

    monkeypatch.setattr(study, "fit", fake_fit)
    result = study.evaluate(forcing, observed, design)
    assert len(calls) == 2
    assert result["test"]["previous_day"]["rmse"] == [24.0, 24.0]
    assert result["training_rows"] == 48 and result["test_rows"] == 24


def fixture() -> tuple[bytes, dict[str, object]]:
    first = datetime(2012, 4, 20, 16, 45)
    with io.StringIO(newline="") as stream:
        writer = csv.writer(stream)
        writer.writerows(study.HEADERS)
        for i in range(3):
            timestamp = first + timedelta(minutes=5 * i)
            writer.writerow([timestamp.isoformat(sep=" "), "1", "2", "20", "10"])
        raw = stream.getvalue().encode()
    return raw, {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "observations": 3,
        "interval_seconds": 300,
        "first_timestamp": first.isoformat(sep=" "),
        "last_timestamp": (first + timedelta(minutes=10)).isoformat(sep=" "),
    }


def test_input_identity_and_schema() -> None:
    raw, contract = fixture()
    timestamps, forcing, observed = study.load_observations(raw, contract)
    assert len(timestamps) == 3
    np.testing.assert_array_equal(forcing, np.tile([20.0, 10.0], (3, 1)))
    np.testing.assert_array_equal(observed, np.tile([1.0, 2.0], (3, 1)))
    with pytest.raises(ValueError, match="pinned identity"):
        study.load_observations(raw + b"\n", contract)
    bad = raw.replace(b"16:50:00", b"16:51:00")
    with pytest.raises(ValueError, match="Irregular"):
        study.load_observations(bad, contract | {"sha256": hashlib.sha256(bad).hexdigest()})


def test_actual_sdk_reads_only_verified_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = pytest.importorskip("data_platform_access.cache")
    errors = pytest.importorskip("data_platform_access.errors")
    raw, contract = fixture()
    monkeypatch.setenv("DATA_PLATFORM_RAW_CACHE", str(tmp_path / "raw"))
    monkeypatch.setenv("DATA_PLATFORM_CURATED_CACHE", str(tmp_path / "curated"))
    monkeypatch.setenv("DATA_PLATFORM_POLICY", "canonical")

    def refuse_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    monkeypatch.setattr(socket, "getaddrinfo", refuse_network)
    with pytest.raises(errors.NotInCache):
        study.resolve_input(contract)
    path = cache.Cache.from_env().store(
        cache.EntryKind.RAW, contract["sha256"], contract["size_bytes"], io.BytesIO(raw)
    )
    assert study.resolve_input(contract) == path
    path.write_bytes(b"corrupt")
    with pytest.raises(errors.VerificationFailed):
        study.resolve_input(contract)
