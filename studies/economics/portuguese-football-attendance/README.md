# Portuguese football attendance and the Big Three

Status: source coverage verified; descriptive method implemented; no match-level
results or hosted archive yet. Do not interpret this as an empirical finding.

## Source and coverage

The [registry record](https://github.com/DiogoRibeiro7/data/blob/7117f127259301faa40f461d4d09bccec7ef22b3/external/transfermarkt-games-2026-07-06/metadata.yaml)
identifies the frozen Transfermarkt-derived games file. The
[successful coverage run](https://github.com/DiogoRibeiro7/data/actions/runs/48414667439)
on 9 December 2026 verified the exact compressed SHA-256, 4,995,595 bytes,
3,060 matches and ten complete directed round-robin schedules.
The retained [source evidence](source-evidence.json) transcribes the
aggregate coverage receipt from the job log; the original artifact is
linked for audit. Attendance is reported for 2,667 matches, with 393
missing observations, including 391 in 2019/20 and 2020/21. Outside those
two seasons, 2,446 of 2,448 matches have reported attendance.

The dataset publisher declares CC0 for the
[dataset resources](https://github.com/dcaribou/transfermarkt-datasets/blob/master/data/prep/dataset-metadata.json).
Underlying [Transfermarkt terms](https://www.transfermarkt.com/intern/anb)
reserve database rights and restrict automated extraction. No raw-data
redistribution or canonical archive is approved by this study. No upstream
download, scraper, hosted workflow or new dependency is introduced. Use
only a lawfully retained, verified local input supplied through the shared
data-platform workflow; no platform archive is assumed to exist. An
article-data.json contract and shared SDK runner specification must wait for
an actual accepted platform vintage. Do not invent catalogue or Parquet pins.
The coverage evidence remains available even if the ephemeral artifact expires.

Club identities are provider IDs: [Benfica 294](https://www.transfermarkt.com/benfica-lissabon/startseite/verein/294),
[Porto 720](https://www.transfermarkt.com/fc-porto/startseite/verein/720)
and [Sporting 336](https://www.transfermarkt.com/sporting-lissabon/startseite/verein/336).
Do not infer club identity from strings or supporter affiliation.

## Prespecified descriptive design

The population is regular-season Primeira Liga fixtures in seasons starting
2016 through 2025, inclusive. For each season, compare the three visitors
within each of the 15 non-big-three home clubs. This controls the host-season
composition by design, not all scheduling, stadium or competitive factors.
A complete triad requires all three attendance values; recorded zero is valid,
missing is not zero. Report the expected and matched host-season counts.

The primary pooled comparison excludes the 2019/20 and 2020/21 seasons
(120 possible matched host-seasons). Report all ten seasons separately and
repeat the pooled comparison excluding 2021/22 as well. The primary pool
weights each matched host-season equally. Totals and means use exactly the
same hosts for all three visitors. Ties are retained, not assigned a winner.
Pairwise differences are computed on the same complete triads.

For an incremental attendance comparison, use the mean attendance at the
same host-season's 14 fixtures against other non-big-three visitors.
Require all 14 baseline observations and the complete triad; report its
separate denominator. Average absolute increments across these blocks.
This is a descriptive contrast, not the causal contribution of a visitor
and not an estimate of the financial loss if a club left the league.

Stadium capacity and historical venue changes, kickoff times, competitive
position, broadcasts, revenue and substitution are not identified by the
coverage receipt. Verify those inputs separately before conditional models
or economic scenarios. Do not treat ticket sales, attendance and unique
supporters as interchangeable measures.

## Publication figures

[figures.py](figures.py) draws the Medium figures from the aggregate summary
written by `analysis.py` and from [source-evidence.json](source-evidence.json).
It never reads match-level data, refuses a summary whose source digest differs
from the pin, and writes each figure as a Medium PNG, a print PDF and its
metadata through `medium_research.visualisation.export_pair`:

```bash
poetry run python studies/economics/portuguese-football-attendance/figures.py --summary /path/to/private/attendance-summary.json --output /path/to/new-figures-dir
```

Five figures: `attendance-coverage` (recorded and missing attendance by season,
from the coverage receipt), `seasonal-means`, `paired-outcomes`,
`benfica-gap-by-season` and `increment-over-ordinary` (from the summary).
Published copies live in [publication/figures](publication/figures). The
coverage figure depends only on the committed receipt. The other four were
drawn from the verified aggregate summary of the private empirical run
48428184762 (summary SHA-256
`e6814be5b7ddbf6504231d7381cde96a2d19fdd21ca844c4ca94acd1ff40dd20`, artifact
ZIP `2e189858e07b39043df25955d85fe2150322ee525b342a4417c3c7fe6741475c`, both
checked before drawing). The summary itself is not committed while the rights
review is open. Never draw these figures from synthetic or hand-typed numbers.

## Offline checks

From the repository root:

```bash
poetry run pytest -q tests/test_portuguese_football_attendance.py
poetry run ruff check .
poetry run mypy src tests
```

Once a reviewed local file is available, the standalone calculation can be
run without contacting any provider:

```bash
poetry run python studies/economics/portuguese-football-attendance/analysis.py --input /path/to/verified/games.csv.gz --output /path/to/private/attendance-summary.json
```

The entry point verifies the pinned original bytes, all ten schedules and
attendance missingness against the coverage receipt. It refuses to overwrite
existing output and exports only aggregate statistics. Keep the output
private until the evidence, rights, accuracy and publication handoff are
reviewed. A synthetic test is not a successful historical run.
