"""Offline tests of the research-to-platform boundary; no SDK install needed."""

from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from medium_research import inputs


@dataclass
class FakeResolution:
    """A minimal stand-in for an SDK contract resolution."""

    value: dict[str, object]
    metadata: dict[str, object]

    def describe(self) -> dict[str, object]:
        """Return the retrieval metadata without modification."""
        return self.metadata


@dataclass
class FakeClient:
    """Record calls while keeping all tests local and deterministic."""

    result: FakeResolution
    calls: list[tuple[Path, str]] = field(default_factory=list)

    def resolve_contract(self, path: Path, *, policy: str) -> FakeResolution:
        """Return the fixture and record the selected policy."""
        self.calls.append((path, policy))
        return self.result


def test_resolve_preserves_report_and_metadata(tmp_path: Path) -> None:
    """The adapter preserves SDK evidence and always requests offline access."""
    path = tmp_path / "article-data.json"
    report: dict[str, object] = {"article_id": "example", "datasets": {}}
    metadata: dict[str, object] = {"metadata": [{"verified": True, "policy": "offline"}]}
    client = FakeClient(FakeResolution(report, metadata))
    result = inputs.resolve_article_data(path, client=client)
    assert client.calls == [(path, "offline")]
    assert result.report == report
    assert result.retrieval == metadata


def test_default_client_has_no_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Construct the SDK client lazily, without configuring a remote archive."""
    cache = object()
    client = FakeClient(FakeResolution({}, {}))
    options: list[tuple[object, str]] = []

    def make_client(*, cache: object, policy: str) -> FakeClient:
        options.append((cache, policy))
        return client

    modules = {
        "data_platform_access.cache": SimpleNamespace(
            CacheConfig=SimpleNamespace(from_env=lambda: cache)
        ),
        "data_platform_access.client": SimpleNamespace(DataClient=make_client),
    }
    monkeypatch.setattr(inputs, "import_module", lambda name: modules[name])
    path = tmp_path / "article-data.json"
    inputs.resolve_article_data(path)
    assert options == [(cache, "offline")]
    assert client.calls == [(path, "offline")]


def test_cache_error_is_not_retried(tmp_path: Path) -> None:
    """A missing or invalid pinned input must stop the analysis."""

    class MissingClient:
        def resolve_contract(self, path: Path, *, policy: str) -> FakeResolution:
            raise ValueError("cache miss")

    with pytest.raises(ValueError, match="cache miss"):
        inputs.resolve_article_data(tmp_path / "article-data.json", client=MissingClient())


def test_optional_dependency_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only a missing SDK itself receives installation guidance."""

    def missing(name: str) -> ModuleType:
        raise ModuleNotFoundError("SDK not installed", name="data_platform_access")

    monkeypatch.setattr(inputs, "import_module", missing)
    with pytest.raises(RuntimeError, match="Install the platform extra"):
        inputs.resolve_article_data(tmp_path / "article-data.json")
