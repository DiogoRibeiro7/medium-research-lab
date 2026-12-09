"""Exercise the installed platform SDK with a tiny, synthetic verified cache."""

import hashlib
import json
import shutil
import socket
import subprocess
from dataclasses import dataclass
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

import pytest

from medium_research.inputs import resolve_article_data
from medium_research.runner import run_experiment

ROOT = Path(__file__).resolve().parents[1]
DATASET = "fixture.observations"


@dataclass(frozen=True, slots=True)
class CachedFixture:
    """Paths and identities of test-only inputs, never a production vintage."""

    contract: Path
    parquet: Path
    catalogue_sha256: str
    parquet_sha256: str


def digest(payload: bytes) -> str:
    """Hash the actual bytes of a synthetic fixture."""
    return hashlib.sha256(payload).hexdigest()


def canonical(document: object) -> bytes:
    """Encode fixture metadata using the platform's canonical JSON format."""
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()


@pytest.fixture(params=["csv", "xlsx-flat"])
def cached_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> CachedFixture:
    """Build a real Parquet file with either supported source-format identity."""
    if find_spec("data_platform_access") is None:
        pytest.skip("Install the platform extra to exercise the actual SDK")
    # A broken installation must fail, not become a skipped integration test.
    arrow = import_module("pyarrow")
    parquet = import_module("pyarrow.parquet")
    import_module("data_platform_access.client")

    def refuse_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Network access during offline SDK integration")

    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse_network)
    monkeypatch.setattr(socket, "create_connection", refuse_network)
    monkeypatch.setattr(socket, "getaddrinfo", refuse_network)

    source_format = str(request.param)
    # Only the archive reader runs here; source bytes are synthetic provenance.
    raw = b"year,value\n2020,1.5\n2021,2.5\n"
    source_filename = "observations.csv" if source_format == "csv" else "observations.xlsx"
    table = arrow.Table.from_pydict(
        {"year": [2020, 2021], "value": [1.5, 2.5]},
        schema=arrow.schema([
            arrow.field("year", arrow.int64(), nullable=False),
            arrow.field("value", arrow.float64()),
        ]),
    )
    provisional = tmp_path / "table.parquet"
    parquet.write_table(table, provisional)
    payload = provisional.read_bytes()
    artifact_hash = digest(payload)
    cache = tmp_path / "cache"
    artifact = cache / "curated" / "parquet" / "v1" / f"{artifact_hash}.parquet"
    artifact.parent.mkdir(parents=True)
    provisional.rename(artifact)

    # The receipt is deliberately synthetic. Its source pins refer only to this fixture.
    commit = "a" * 40
    receipt = {
        "schema_version": 1,
        "family": "generic-silver",
        "registry": {"repository": "DiogoRibeiro7/data", "commit": commit},
        "inventory_sha256": digest(b"synthetic inventory"),
        "catalog_sha256": digest(b"synthetic source catalogue"),
        "recipe_sha256": digest(b"synthetic recipe"),
        "engine_version": f"pyarrow {arrow.__version__}",
        "tables": [{
            "dataset_id": DATASET,
            "layer": "silver",
            "model_version": 1,
            "format": source_format,
            "columns": [
                {"name": "year", "type": "BIGINT", "nullable": False},
                {"name": "value", "type": "DOUBLE", "nullable": True},
            ],
            "grain": ["year"],
            "rows": 2,
            "sources": [{
                "dataset_id": "fixture",
                "path": f"datasets/fixture/raw/{source_filename}",
                "sha256": digest(raw),
                "size_bytes": len(raw),
            }],
            "parquet_sha256": artifact_hash,
            "size_bytes": len(payload),
            "artifact": f"parquet/{artifact_hash}.parquet",
        }],
    }
    manifest = receipt | {
        "schema_version": 2,
        "vintage_sha256": digest(canonical(receipt)),
        "sources": [{
            "dataset_id": "fixture",
            "registry_commit": commit,
            "title": "Synthetic integration observations",
            "description": "Two generated rows for an offline test only.",
            "source": {
                "publisher": "Synthetic fixture",
                "url": "https://example.org/fixture",
                "snapshot": "test-only",
            },
            "license_name": "Test fixture",
            "license_url": "https://example.org/fixture-license",
            "redistribution": "allowed",
            "metadata_url": (
                f"https://github.com/DiogoRibeiro7/data/blob/{commit}/"
                "datasets/fixture/metadata.yaml"
            ),
        }],
    }
    catalogue_bytes = canonical(manifest)
    catalogue_hash = digest(catalogue_bytes)
    catalogue = cache / "curated" / "catalog" / "v2" / f"{catalogue_hash}.json"
    catalogue.parent.mkdir(parents=True)
    catalogue.write_bytes(catalogue_bytes)

    contract = tmp_path / "article-data.json"
    contract.write_bytes(canonical({
        "schema_version": 1,
        "article_id": "fixture-study",
        "datasets": [{
            "name": "observations",
            "dataset_id": DATASET,
            "catalog_sha256": catalogue_hash,
            "parquet_sha256": artifact_hash,
            "columns": ["value"],
        }],
    }))
    monkeypatch.setenv("DATA_PLATFORM_CACHE_DIR", str(cache))
    monkeypatch.setenv("DATA_PLATFORM_CURATED_CACHE", str(cache / "curated"))
    monkeypatch.setenv("DATA_PLATFORM_RAW_CACHE", str(cache / "raw"))
    # Even a configured hosted archive must not change the lab's offline policy.
    monkeypatch.setenv("DATA_PLATFORM_POLICY", "canonical")
    monkeypatch.setenv("DATA_PLATFORM_ARCHIVE", "r2")
    return CachedFixture(contract, artifact, catalogue_hash, artifact_hash)


def test_real_cached_contract(cached_inputs: CachedFixture) -> None:
    """Resolve exact bytes and selected columns through the actual SDK."""
    fixture = cached_inputs
    result = resolve_article_data(fixture.contract)
    assert result.report["contract_sha256"] == digest(fixture.contract.read_bytes())
    datasets = result.report["datasets"]
    assert isinstance(datasets, dict)
    entry = datasets["observations"]
    assert Path(entry["path"]).resolve() == fixture.parquet.resolve()
    assert entry["selected_columns"] == ["value"]
    assert entry["parquet_sha256"] == fixture.parquet_sha256
    records = result.retrieval["metadata"]
    assert isinstance(records, list) and len(records) == 1
    record = records[0]
    assert record["verified"] is True and record["from_cache"] is True
    assert record["policy"] == "offline"
    assert record["catalog_sha256"] == fixture.catalogue_sha256
    assert record["artifact_sha256"] == fixture.parquet_sha256
    parquet = import_module("pyarrow.parquet")
    assert parquet.read_table(entry["path"], columns=["value"]).to_pylist() == [
        {"value": 1.5}, {"value": 2.5}
    ]


@pytest.mark.parametrize("failure", ["missing", "corrupt", "mismatched-pin"])
def test_real_sdk_fails_closed(cached_inputs: CachedFixture, failure: str) -> None:
    """Never substitute a vintage or repair corrupted bytes implicitly."""
    errors = import_module("data_platform_access.errors")
    fixture = cached_inputs
    if failure == "missing":
        fixture.parquet.unlink()
        expected = errors.NotInCache
    elif failure == "corrupt":
        payload = fixture.parquet.read_bytes()
        fixture.parquet.write_bytes(bytes([payload[0] ^ 1]) + payload[1:])
        expected = errors.VerificationFailed
    else:
        document = json.loads(fixture.contract.read_bytes())
        document["datasets"][0]["parquet_sha256"] = digest(b"a different artifact")
        fixture.contract.write_bytes(canonical(document))
        expected = errors.ResolutionError
    with pytest.raises(expected):
        resolve_article_data(fixture.contract)
    if failure == "corrupt":
        assert digest(fixture.parquet.read_bytes()) != fixture.parquet_sha256
    elif failure == "missing":
        assert not fixture.parquet.exists()


def test_platform_runner_replay(tmp_path: Path, cached_inputs: CachedFixture) -> None:
    """Run an actual cached-table analysis and preserve only public provenance."""
    root = tmp_path / "checkout"
    study = root / "studies" / "statistics" / "fixture-study"
    study.mkdir(parents=True)
    shutil.copy2(ROOT / "poetry.lock", root / "poetry.lock")
    shutil.copy2(cached_inputs.contract, study / "article-data.json")
    (study / "study.json").write_bytes(canonical({
        "schema_version": 1, "id": "fixture-study", "domain": "statistics",
        "title": "Offline SDK fixture", "status": "planned",
        "questions": ["Can verified cached bytes be analysed and replayed?"],
    }))
    (study / "config.json").write_text("{}", encoding="utf-8")
    (study / "run.json").write_bytes(canonical({
        "schema_version": 1, "study_id": "fixture-study", "analysis_id": "fixture-study",
        "data_mode": "platform", "seed": None, "configuration": "config.json",
        "article_data": "article-data.json", "outputs": ["result.json"],
    }))
    (study / "analysis.py").write_text(
        '''import argparse
import json
from pathlib import Path
import pyarrow.parquet as pq

parser = argparse.ArgumentParser()
parser.add_argument("--config", type=Path, required=True)
parser.add_argument("--output-dir", type=Path, required=True)
parser.add_argument("--inputs", type=Path, required=True)
args = parser.parse_args()
entry = json.loads(args.inputs.read_text())["datasets"]["observations"]
values = pq.read_table(entry["path"], columns=entry["selected_columns"])["value"].to_pylist()
(args.output_dir / "result.json").write_text(json.dumps({"sum": sum(values)}))
''',
        encoding="utf-8",
    )
    for command in (
        ["init", "-q"],
        ["add", "."],
        ["-c", "user.name=Fixture", "-c", "user.email=test@example.com", "-c",
         "commit.gpgsign=false", "commit", "-qm", "platform integration fixture"],
    ):
        subprocess.run(["git", "-C", str(root), *command], check=True, timeout=15)
    spec = (study / "run.json").relative_to(root).as_posix()
    first, replay = tmp_path / "first", tmp_path / "replay"
    evidence = run_experiment(root, spec, first)
    assert run_experiment(root, spec, replay, expected=evidence) == evidence
    assert evidence["retrieval"] == [{
        "dataset_id": DATASET,
        "catalog_sha256": cached_inputs.catalogue_sha256,
        "artifact_sha256": cached_inputs.parquet_sha256,
        "size_bytes": cached_inputs.parquet.stat().st_size,
    }]
    result = first / study.relative_to(root) / "result.json"
    assert json.loads(result.read_text()) == {"sum": 4.0}
    assert str(tmp_path) not in (first / "manifest.json").read_text()
    assert (first / "manifest.json").read_bytes() == (replay / "manifest.json").read_bytes()
