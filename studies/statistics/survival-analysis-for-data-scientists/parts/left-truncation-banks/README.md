# Part 2: left truncation and delayed entry on the age of US banks

## Question

How does the hazard of failure of a US commercial bank depend on its age, and
what happens to the answer when banks founded long before the records begin
are counted as if they had been observed since their founding?

## Data

FDIC BankFind Suite (US public domain), read from the registry snapshot
`fdic-bankfind-institutions-failures-2026-12-11` pinned in
[inputs.json](inputs.json): every institution the FDIC has insured since
1934 (27,839, with establishment, insurance and end dates and charter class)
and the FDIC's list of 4,120 failures and assistance transactions. The data
registry acquired both in GitHub Actions on 11 December 2026. Part 2 was
planned on Backblaze drive statistics. Those need a curation job in
data-platform-lab that was not ready, and the author chose the FDIC data
instead (11 December 2026).

## Design

- **Population.** Commercial banks: national, state member and state
  non-member charters (`BKCLASS` N, SM, NM), by the class in the
  institutions file. The other 6,140 institutions are left out: 5,946
  savings associations, savings banks and other savings institutions
  (savings associations were insured by the FSLIC until 1989) and 194 in
  smaller classes. One 1993 failure recorded as a commercial bank at failure
  belongs to an institution classed as a savings bank and is left out with it.
- **Event.** A failure in the FDIC's list (`RESTYPE` FAILURE), joined on the
  certificate number. Mergers and every other exit are censored at the end
  date, so the curves are failure-free survival with other exits censored
  (cause-specific), and the rates are cause-specific hazards.
- **Time scale.** Age: years since the establishment date.
- **Window.** Before 1970 no commercial-bank failure in the failure list
  links to a record in the institutions file, so the banks that failed then
  are missing from the population. From 1977 every one links. The window
  opens on 1 January 1977 and closes on 11 December 2026.
- **Entry.** Each bank enters at the latest of its establishment, its
  insurance date and 1 January 1977, at the age it had then, and is at risk
  at age *t* only if its entry age is below *t* and its exit age is at
  least *t*.
- **Estimators.** Product-limit (Kaplan-Meier with delayed entry, the
  Tsai-Jewell-Wang estimator) with Greenwood log-log intervals, and failures
  per 1,000 bank-years by age band. Each is computed three ways: with
  delayed entry, naively from age zero, and for banks founded from 1977
  only, which enter at birth. Rates by age band within five calendar periods
  (Lexis split). A simulation with a known piecewise-constant hazard,
  observed through the same window, checks both estimators.

## Results

`publication/results/results.json` holds every number, from the snapshot at
registry commit `5cbe5c6` (acquisition branch, to be repinned to main once merged).
`publication/figures` holds
six figures, each drawn for Medium (PNG) and for print (PDF, 117 mm). Two
runs give byte-identical results.

- Commercial-bank failures 1934 to 1969: 481, none linked. 1970 to 1976:
  51 of 53 linked. 1977 to 2026: 1,964, all linked.
- 20,816 commercial banks under observation, 1,963 failures. 14,346 were
  alive on 1 January 1977 and enter late; 6,047 were founded from 1977
  (831 failures). Median entry age 34.5 years. Other exits in the window,
  mostly mergers, 15,136, and 3,717 banks open on 11 December 2026.
- Exposure: 457,006 bank-years with delayed entry, 1,265,115 counted from
  founding.
- Share without a failure, delayed entry against naive: age 10, 90.3%
  against 96.9%; age 20, 83.8% against 95.1%; age 50, 72.2% against 92.5%;
  age 100, 62.9% against 86.4%. Banks founded from 1977: 88.3% at 10, 82.6%
  at 20, 73.1% at 49.
- Failures per 1,000 bank-years with delayed entry: 2.56 (0 to 2), 15.51
  (3 to 5), 11.82 (6 to 10), 7.19 (11 to 20), 4.92 (21 to 50), 2.73 (51 to
  100), 1.56 (101 and over). Naive: 0.74, 4.83, 3.45, 1.84, 0.92, 1.31, 1.27.
- By period: 10.0 per 1,000 bank-years in 1984 to 1993 and 9.29 in 2008 to
  2014, 0.47 to 1.13 in the quiet periods. The peak age band is 3 to 5 in
  the first crisis (32.2) and 6 to 10 in the second (25.3).
- Window opened in other years (delayed entry): 1970, 21,661 banks, 2,014
  failures, 91.5% without a failure at 10 and 76.2% at 50, peak 13.6 at 3
  to 5. 1985, 18,827 banks, 1,771 failures, 88.0% and 66.6%, peak 19.3.
  1995, 12,918 banks, 517 failures, 94.5% and 79.2%, peak 8.7 at 6 to 10.
  The shape holds, the level follows the calendar years inside the window.
- Simulation (40,000 banks, 19,569 observed): true share without a failure
  at age 50 0.720, delayed entry 0.719, naive 0.828.

## Reproducing

    python studies/statistics/survival-analysis-for-data-scientists/parts/left-truncation-banks/analysis.py \
      --registry /path/to/data --output /tmp/part2
    PYTHONPATH=src python studies/statistics/survival-analysis-for-data-scientists/parts/left-truncation-banks/figures.py \
      --results /tmp/part2/results.json --output /tmp/part2-figures

The tests in `tests/test_survival_left_truncation_banks.py` use synthetic data only.
