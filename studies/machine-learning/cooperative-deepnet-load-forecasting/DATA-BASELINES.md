# Data gate and validation baselines

## Verified inputs

The raw contract selects the existing canonical registry dataset, not the live
Energy-Charts API. Its exact registry commit is
[`bc1ef7e02e1e6c678c0c55aa26c6d9b84abaeb4b`](https://github.com/DiogoRibeiro7/data/tree/bc1ef7e02e1e6c678c0c55aa26c6d9b84abaeb4b/datasets/energy-charts-public-power-fr-es-it-de-2016-2025-2026-12-07).
The metadata blob is `13cf887d9c72c2fc31aacb8799746f8e4c8f6b1b`.
Fraunhofer Institute for Solar Energy Systems ISE, Energy-Charts, is the source;
the registry declares CC BY 4.0 as the default. No response contained an
explicit licence field. The pinned source files each had one actual
`Load` series with a timestamp array of matching length. Load is MW rather
than an interval energy total.

The 40 files were read through the GitHub registry connector at that exact
commit and independently hashed over the returned UTF-8 bytes. All 40 SHA-256
and byte-count comparisons against the registry metadata matched
(97,716,683 bytes total). The [source audit](source-audit.json) records each
file's sampling cadence, timestamp range, absence/presence of response
licence, invalid source-row count and hourly coverage. We did not contact
the original provider or verify the production R2/cache in this session.

There were 692,616 original rows across the four countries; the files had
regular 900- or 3,600-second interval-start timestamps. Year-boundary
intervals were contiguous for each country and UTC conversion reveals that
the data begins 2015-12-31 23:00 UTC and ends with the hour starting
2025-12-31 22:00 UTC, not midnight at the end of 2025. All 15-minute bins
are averaged by duration (equal 15-minute intervals); hourly values are
unchanged. No intervals are summed as energy. Of 350,688 country-hour
bins, 350,555 were complete and 133 incomplete; 239 original rows were
invalid or missing. All incomplete bins remain missing. Reject any later
unexpected irregular cadence, overlapping source files, or explicit
unreviewed response licence rather than guessing.

## Real-data baseline results (validation only)

The audit tool formed complete hourly means from the hash-verified input
files and transferred the resulting hourly panel to the Python evaluator.
This is real registry data, not a simulation. The initial connector-derived
run preceded the production SDK replay;
the committed Python normaliser was exercised on synthetic fixtures and
on the actual hash-verified France and Germany 2016 files. Both independent
normalisations agreed on every one of their 8,784 hourly bins (within 1e-8 MW).
The original report is [baseline-validation.json](baseline-validation.json).
The full canonical and offline SDK materialisation-to-normalisation replays
subsequently matched every reported value exactly. See
[verification evidence](data-replay.json) and [validation report](VALIDATION.md).

| Split | Complete four-country forecast days | Rejected days |
| --- | ---: | ---: |
| 2016–2021 training | 1,947 | 245 |
| 2022–2023 validation | 648 | 82 |
| 2024–2025 test | Not scored | Not assessed |

The missing-day restriction removes about 11.2% of the training and
validation origins. This may select a systematically easier or harder set
of days. Report this coverage limitation when comparing all models. The
test period was included in the source-format and integrity audit only;
no test losses or model-selection results were computed.

Every baseline sees the same complete 168-hour history and target support.
Per-country scales are the mean absolute MW of the accepted training targets
alone, frozen for validation. Ridge uses all 672 scaled historical load
coordinates and four deterministic day-of-week and annual-cycle sine/cosine
features. Its 96-output regression has an unpenalized intercept and common
slope penalty. The preselected candidate penalties are 0.1, 1, 10 and 100;
the validation winner is 1.0, using unrounded loss. Record all candidates
rather than presenting only the winner.

| Baseline | Equal-country normalized validation MAE | France MAE (MW) | Spain MAE (MW) | Italy MAE (MW) | Germany MAE (MW) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Daily seasonal naive | 6.6763% | 2,604 | 1,742 | 2,892 | 3,946 |
| Weekly seasonal naive | 5.4964% | 3,520 | 1,412 | 2,032 | 2,420 |
| Ridge (alpha = 1.0) | 2.7058% | 1,252 | 758 | 1,051 | 1,493 |

Ridge reduced the normalized validation MAE by 50.77% relative to weekly
naive on these origins. This is training-scale-normalized MAE, **not**
MAPE or a probability of accuracy. The ridge result is validation-selected,
not an independent test estimate. It is not evidence in favour of Co-DeepNet.

## Reproduce with the existing data platform

From the repository root install the existing locked platform and science
extras; do not resolve new dependencies:

```bash
poetry sync --extras platform --extras science
```

Materialise the [pinned raw contract](raw-contract.json) through the released
access SDK's offline cache policy. The contract stores files under the
study's ignored `.cache` directory. Run from repository root:

```python
from pathlib import Path

from data_platform_access.cache import Cache
from data_platform_access.policy import Policy
from data_platform_access.raw import RawFiles

study = Path("studies/machine-learning/cooperative-deepnet-load-forecasting")
result = RawFiles(Cache.from_env(), policy=Policy.OFFLINE).materialise(
    [study / "raw-contract.json"], Path.cwd()
)
print(result.value)
```

If the cache is missing the exact pins, prepare it through the owner-managed
platform. An explicitly authorised setup may use the SDK's canonical
raw-registry transport (not a live upstream download):

```python
from data_platform_access.raw import RawTransportFactory

result = RawFiles(
    Cache.from_env(),
    transport=RawTransportFactory.registry(),
    policy=Policy.CANONICAL,
).materialise([study / "raw-contract.json"], Path.cwd())
```

Replay the parser and validation benchmark on the immutable workspace bytes:

```bash
poetry run python studies/machine-learning/cooperative-deepnet-load-forecasting/baselines.py \
  --output studies/machine-learning/cooperative-deepnet-load-forecasting/artifacts/baseline-replay.json
```

Compare every source file's checksum, cadence, timestamp range and coverage
with the recorded audit; compare day counts, scales, selected penalty and
numeric metrics with the validation report (within floating-point tolerance).
The report refuses existing output paths instead of overwriting evidence.
Do not score holdout outcomes at this stage. No new workflow or duplicate
data-platform downloader has been added.

## Next gate

The source-to-baseline SDK replay, model implementation and validation runs
are complete. See [validation and confirmation freeze](VALIDATION.md).
The held-out test losses remain unopened.
