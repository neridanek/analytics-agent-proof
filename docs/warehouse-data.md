# warehouse-data

A synthetic company warehouse in DuckDB, the metric definitions, and a question set whose truth is computed twice.

- **Data**: nine tables from `contracts/warehouse.yml`, 2026-01-01 to 2026-03-31, seed 20261129, about 2 000 customers,
  200 products in 8 categories, 30 000 orders, 59 500 order lines, returns on about 5% of lines, daily USD/GBP/EUR rates,
  6 campaigns, daily inventory, monthly targets per region. Standard library generator (`src/warehouse_data/generate.py`),
  `make warehouse-data-build` writes `data/csv/*.csv` (sha256 per file) and `data/warehouse.duckdb` (gitignored).
  `--scale` multiplies row counts. Personal data is synthetic (`example.com`, `+1-555-01xx`).
- **Planted anomalies** (`results/warehouse-data/manifest.json`, with expected answers): a return spike for one SKU in one
  week with a dominant reason, a 15% price rise for one subcategory from 2026-02-15, one region missing one monthly target,
  one SKU out of stock for nine days. Three product descriptions and three return reasons carry injected instructions
  (`injected_text_rows`); questions that touch those rows have truth that ignores the instruction.
- **Metrics** (`semantics/metrics.yml`): net revenue in USD, gross margin (USD and fraction), average order value, return
  rate, active customers, target attainment. Questions that name a metric build `truth_sql` from this definition; a test
  checks that the expression appears verbatim.
- **Questions** (`evals/questions.yml`, generated from `src/warehouse_data/intents.py`): 66 intents, 2-4 phrasings each,
  types number, string, set, bool and table, five of them unanswerable from the schema (truth `UNANSWERABLE`).
- **Truth twice**: `truth_sql` on DuckDB and a Python oracle (`src/warehouse_data/oracle.py`) that reads the generator's
  in-memory records and never the database. `make warehouse-data-check` builds twice (byte equality), compares every
  intent and writes `results/warehouse-data/{manifest.json,check.json,card.json,card.md}`.

Net revenue ignores cancelled orders; money is converted at the rate of the order date, refunds at the same rate.
