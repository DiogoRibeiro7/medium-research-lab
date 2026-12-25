# A balanced economy for Portugal

**Status:** active. Companion research for the book *A Balanced Economy for Portugal: Realistic Goals and
Paths* (private manuscript, research-articles-medium, `books/a-balanced-economy-for-portugal/`). One part per
chapter that needs data. The book states its goals in measures closest to the lives of residents (income,
consumption and their distribution), so the study's first task is to measure where Portugal stands on each.

## Programme

New programme, started in the lab because it has no earlier companion. The related study
[productive-investment-capital-labour-tax](../productive-investment-capital-labour-tax/README.md) models the
statutory taxation of wages, dividends, interest and gains in Portugal and is a separate programme. The book's
tax chapter may cite it, not duplicate it.

## Parts

| Part | Book chapter | Status |
| --- | --- | --- |
| [production-income-consumption](parts/production-income-consumption/README.md) | GDP per Capita, National Income and Household Consumption | run and replay verified |
| [productivity-prices](parts/productivity-prices/README.md) | Productivity Measured in Prices | run and replay verified |
| [margins-returns](parts/margins-returns/README.md) | Profit Margins and Returns on Capital | run and replay verified |

## Data

Every Eurostat input comes from registry snapshots curated by the data platform (`balanced-economy` and
`balanced-economy-prices` jobs) and pinned by catalogue and Parquet SHA-256 in each part's `article-data.json`. Published constants that are not Eurostat tables are recorded in the part's `config.json`
with their source.
