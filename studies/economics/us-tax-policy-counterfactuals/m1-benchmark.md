# M1 benchmark replication record

## Status on 17 December 2026

The empirical replication remains blocked. The [author archive](https://eml.berkeley.edu/~dromer/papers/DataSet.zip)
and [AEA data link](https://www.aeaweb.org/aer/data/june2010/20080421_data.zip)
were inaccessible through the retrieval service. This does not establish
that the files are unavailable elsewhere. Neither archive has a verified
digest here. The pinned baseline lacks both the narrative shock series
and the original output vintage. No empirical coefficient was estimated.

## Target fixed before estimation

[Romer and Romer (2010)](https://eml.berkeley.edu/~dromer/papers/RomerandRomerAERJune2010.pdf),
equation (6), notes 13–14 and Figure 4, report a trough of −3.08 log
percent at horizon 10 with t = −3.53. These are comparison targets only.
The later subsample VAR also reports a fall of 3.08 percent at a different
horizon. It is a different specification.

Regress 100 times quarterly log GDP growth (unannualised) on a constant
and the current and previous 12 quarterly exogenous tax changes in
percentage points of GDP. A positive unit is a tax increase of 1% of GDP.
Use 1950Q1 through 2007Q4 inclusive (232 observations, 218 residual degrees
of freedom). At each horizon sum the coefficients from impact through that
lag. Use conventional OLS covariance including the cross terms for this
benchmark. Check the original code for any variance convention differences
before interpreting a mismatch. Dependence-robust inference belongs to the
extension.

## Input and execution

Preserve the original package in the data platform after checking access
rights. Record its hash, file and worksheet, column mapping, transformations
and extract SHA-256 independently. Supply a UTF-8 CSV with this exact header

```csv
quarter,exogenous_nonretro_pct_gdp,nipa_1_1_3_gdp_20080217
```

Include 244 ordered quarterly rows from 1947Q1 through 2007Q4. Use the
authors' exogenous liability series without retroactive adjustments.
Enter zero only where the source establishes no change. GDP is the
NIPA Table 1.1.3 chain quantity index accessed February 17, 2008.
Levels before 1949Q4 may be blank. Do not substitute legislative scores
or today's revised GDP. From this directory run

```sh
python m1_benchmark.py "$EXTRACT" --sha256 "$REGISTERED_SHA256" > responses.json
```

A different minimum horizon or either statistic differing at two decimals
returns exit status 1 after writing the curve. Inspect the entire path,
timing, scaling and vintage even if the rounded target matches. A hash
only verifies identity against the supplied pin. It cannot certify provenance.

## Validation and next decision

The offline impulse test checks all 13 responses and their standard errors
against a closed-form example with a shared control mean. A separate local
check used NumPy default_rng(42), 232 by 13 standard normal draws with a
prepended intercept and 232 further draws as the outcome. Maximum absolute
differences from least squares and the conventional covariance calculation
were below 3e-16 for both series.

PR 7/10 should check source availability first. Without verified shocks,
report the identification gap and restrict diagnostics to what the data
support. No published multiplier enters the debt simulation as an estimate
from this study. The benchmark cannot identify individual laws or post-2007
policy responses.

Update, 18 December 2026. A separate [current-vintage reconstruction](m1-responses.md)
uses numerical evidence from the authors' public narrative appendix.
The exact original-vintage replication remains pending.
