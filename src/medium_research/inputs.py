"""Resolve existing article data contracts through the optional platform SDK."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Protocol, cast


class ResolvedContract(Protocol):
    """The report and retrieval metadata returned by the platform SDK."""

    @property
    def value(self) -> dict[str, object]:
        """Return the SDK's verified contract report."""
        ...

    def describe(self) -> dict[str, object]:
        """Return JSON-ready retrieval metadata."""
        ...


class ContractClient(Protocol):
    """Minimal SDK interface required by research studies."""

    def resolve_contract(self, path: Path, *, policy: str) -> ResolvedContract:
        """Resolve the exact pinned dependencies under the specified policy."""
        ...


@dataclass(frozen=True, slots=True)
class ArticleInputs:
    """Verified contract report and the SDK's associated retrieval evidence."""

    report: dict[str, object]
    retrieval: dict[str, object]


def _offline_client() -> ContractClient:
    """Construct the optional SDK client without an archive or a network policy."""
    try:
        cache_module = import_module("data_platform_access.cache")
        client_module = import_module("data_platform_access.client")
    except ModuleNotFoundError as exc:
        if exc.name != "data_platform_access":
            raise
        raise RuntimeError('Install the platform extra: poetry install --extras platform') from exc

    # The optional dependency stays out of the default installation and CI.
    cache_factory = cast(Callable[[], object], cache_module.CacheConfig.from_env)
    client_factory = cast(Callable[..., ContractClient], client_module.DataClient)
    return client_factory(cache=cache_factory(), policy="offline")


def resolve_article_data(path: Path, *, client: ContractClient | None = None) -> ArticleInputs:
    """Resolve an article-data-v1 contract from the shared verified cache only.

    The SDK owns contract validation, exact pins, content verification and cache
    errors. No data acquisition, alternate source or version fallback is attempted.
    Keep the raw report local because it can contain machine-specific paths.
    """
    resolver = _offline_client() if client is None else client
    result = resolver.resolve_contract(path, policy="offline")
    return ArticleInputs(report=result.value, retrieval=result.describe())
