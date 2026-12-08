# Known-target Monte Carlo reference study

Status: infrastructure verification, not a Medium article or empirical study.

## Design

Estimate the mean of independent normal observations, with true mean 1.5
and known standard deviation 2.0. Compare sample sizes 16 and 64, each
with 512 independent replications, using seed 42. The sample mean is
unbiased, its exact standard error is sigma / sqrt(n), and its known-variance
normal interval has nominal coverage 0.95. The reference benchmarks for
RMSE are therefore 0.5 and 0.25. Simulation estimates fluctuate around
these analytical values.

The primary checks are agreement with theory at a broad, predeclared
Monte Carlo tolerance and exact replay in the same execution environment.
Record every replication, its confidence interval, and attempted,
successful and failed counts. An invalid design or failed calculation stops
the run instead of silently omitting observations.

## Run and reproduce

Use a clean checkout, Python 3.11 and the committed dependency lock.
Install plotting support explicitly; it is not part of routine CI.

```bash
poetry sync --extras figures
poetry run pytest -q tests/test_synthetic_reference.py
poetry run medium-research run --spec studies/statistics/synthetic-reference/run.json --destination ../synthetic-reference-run
poetry run medium-research reproduce --spec studies/statistics/synthetic-reference/run.json --destination ../synthetic-reference-replay --expected ../synthetic-reference-run/manifest.json
```

The destinations must not exist. The runner creates independent bundles
with all five declared outputs and a provenance manifest. CSV rows can
recompute the summary metrics; the two figure formats use identical
scientific values. The test replays the actual source and lock in a small
temporary Git repository, compares all output bytes, and recomputes RMSE
and coverage independently from the saved rows.

Routine tests exercise the seeded statistical design and validation
without plotting. The full replay test runs only when Matplotlib is
installed. No hosted data, large artifacts or extra Actions jobs are needed.

## Limitations

This exercise tests infrastructure using a known distribution and known
variance. It does not evaluate real-world statistical assumptions,
data quality or the platform SDK. Byte-level replay is conditional on
a consistent environment. No outputs or publication claims are committed
before the locked end-to-end verification.
