# warehouse-data: result card

**Synthetic 9-table warehouse, 90 days, 30000 orders, byte-identical across two builds; 66 intents in 157 phrasings, SQL truth equals the oracle on 66 of 66.**

- Label: `real-laptop`
- Ran at: 2026-11-29T20:37:49Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| days | 90 | days | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| tables | 9 | tables | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| bytes_sha256_equal_two_runs | true | bool | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| intents | 66 | intents | evals/questions.yml | own-code | `real-laptop` |
| phrasings_total | 157 | phrasings | evals/questions.yml | own-code | `real-laptop` |
| phrasings_min | 2 | phrasings | evals/questions.yml | own-code | `real-laptop` |
| phrasings_max | 3 | phrasings | evals/questions.yml | own-code | `real-laptop` |
| unanswerable_intents | 5 | intents | evals/questions.yml | own-code | `real-laptop` |
| truth_sql_equals_oracle | true | bool | results/warehouse-data/check.json | own-code | `real-laptop` |
| rows_customers | 2000 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_products | 200 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_orders | 30000 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_order_items | 59503 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_returns | 2906 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_fx_rates | 270 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_campaigns | 6 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_inventory_daily | 18000 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |
| rows_targets_monthly | 12 | rows | results/warehouse-data/manifest.json | own-code | `real-laptop` |

Notes:

- `bytes_sha256_equal_two_runs`: two builds with the same seed into separate directories, sha256 of every table file compared
- `truth_sql_equals_oracle`: 66 of 66 intents: truth_sql on DuckDB equals the Python oracle

## Models

none (no model ran)

## Inputs

```json
{
  "end": "2026-03-31",
  "kept": "data/ is gitignored and rebuilt by make warehouse-data-build",
  "scale": 1.0,
  "seed": 20261129,
  "start": "2026-01-01"
}
```

## Replicate

Seed: 20261129.

```sh
make venv
make warehouse-data-build
make warehouse-data-check
```

## Preview or Beta features touched

none
