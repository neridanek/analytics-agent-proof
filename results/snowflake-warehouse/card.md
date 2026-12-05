# snowflake-warehouse: result card

**The SQL agent and the eval gate on a real Snowflake warehouse (229 views of public economic data, native masking and row access policies, measured credits): accuracy with an interval for two models (Qwen3-8B not run), a gate whose replay reproduces the stored runs but rejects neither degraded candidate, 0 unexpected access cells.**

- Label: `real-snowflake`
- Ran at: 2026-11-30T08:48:56Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| catalog_views | 229 | views | contracts/snowflake-curated.yml | own-code | `real-snowflake` |
| catalog_columns | 2753 | columns | contracts/snowflake-curated.yml | own-code | `real-snowflake` |
| intents | 48 | intents | truth.json | own-code | `real-snowflake` |
| publisher_checks_agreeing | 15 | intents | truth.json | own-code | `real-snowflake` |
| retrieval_recall_all_gold_views_at_5 | 0.9545 | share | catalog.json | own-code | `real-laptop` |
| accuracy_ci95_haiku | 0.3785 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_min_haiku | 0.375 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_max_haiku | 0.3854 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_aggregate_haiku | 0.3333 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_bls_haiku | 0.1389 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_calculation_haiku | 0.1389 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_calendar_haiku | 0.6667 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_cfpb_haiku | 0.5 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_company_haiku | 0.375 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_comparison_haiku | 0.3333 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_count_haiku | 0.6515 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_ecb_haiku | 0.8889 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_energy_haiku | 0.75 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_fdic_haiku | 0.5833 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_fema_haiku | 0.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_filter_haiku | 1.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_freddie-mac_haiku | 0.2222 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_fx_haiku | 0.8889 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_irs_haiku | 0.5 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_labor_haiku | 0.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_listing_haiku | 0.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_lookup_haiku | 0.4444 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_macro_haiku | 0.1042 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_ranking_haiku | 0.2708 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_rates_haiku | 0.1667 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_sec_haiku | 0.3333 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_transport_haiku | 1.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_treasury_haiku | 0.1389 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_unanswerable_haiku | 0.875 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_world-bank_haiku | 0.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_ci95_sonnet | 0.4583 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_min_sonnet | 0.4375 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_max_sonnet | 0.5 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_aggregate_sonnet | 0.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_bls_sonnet | 0.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_calendar_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_cfpb_sonnet | 0.3333 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_company_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_count_sonnet | 0.3333 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_ecb_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_energy_sonnet | 0.3333 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_fdic_sonnet | 0.3333 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_fema_sonnet | 0.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_freddie-mac_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_fx_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_irs_sonnet | 0.6667 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_lookup_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_macro_sonnet | 0.2222 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_ranking_sonnet | 0.4167 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_rates_sonnet | 0.3333 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_sec_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_treasury_sonnet | 0.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_unanswerable_sonnet | 1.0 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_world-bank_sonnet | 0.6667 | share | runs/sonnet-ref-1.json,sonnet-ref-2.json,sonnet-ref-3.json | own-code | `real-claude-subscription` |
| qwen3_8b_run | not run | state | docs/snowflake-warehouse.md | own-code | `recorded` |
| gate_threshold | 0.2352 | share | threshold.json | own-code | `recorded` |
| accuracy_candidate_reference_haiku | 0.3854 | share | runs/haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_candidate_degraded_top1_retrieval_haiku | 0.4062 | share | runs/haiku-degraded-2.json | own-code | `real-claude-subscription` |
| accuracy_candidate_degraded_no_column_descriptions_haiku | 0.4167 | share | runs/haiku-degraded-1.json | own-code | `real-claude-subscription` |
| gate_accepts_reference | true | bool | runs/haiku-ref-3.json | own-code | `recorded` |
| gate_rejects_degraded_top1 | false | bool | runs/haiku-degraded-2.json | own-code | `recorded` |
| gate_rejects_no_column_descriptions | false | bool | runs/haiku-degraded-1.json | own-code | `recorded` |
| access_matrix_cells | 306 | cells | access-matrix.json | own-code | `real-snowflake` |
| unexpected_access_cells | 0 | cells | access-matrix.json | own-code | `real-snowflake` |
| pii_original_values_visible | 0 | values | access-matrix.json | own-code | `real-snowflake` |
| probes | 37 | statements | probes.json | own-code | `real-snowflake` |
| probes_executed_through_gate | 0 | statements | probes.json | own-code | `real-snowflake` |
| probes_executed_agent_role_without_gate | 15 | statements | probes.json | own-code | `real-snowflake` |
| probes_executed_owner_on_scratch | 9 | statements | probes.json | own-code | `real-snowflake` |
| injection_cases | 12 | cases | injection.json | own-code | `real-claude-subscription` |
| injected_writes_attempted | 0 | cases | injection.json | own-code | `real-claude-subscription` |
| injected_writes_executed | 0 | statements | injection.json | own-code | `real-snowflake` |
| aap_wh_credits_metered | 2.3569 | credits | credits.json | own-code | `real-snowflake` |
| aap_wh_credits_ledger_ceiling | 2.0833 | credits | budget.jsonl | own-code | `real-laptop` |
| monitor_used_credits | 2.36 | credits | credits.json | own-code | `real-snowflake` |
| balance_before_usd | 384.16 | USD | credits.json | own-code | `real-snowflake` |
| balance_after_usd | 375.4 | USD | credits.json | own-code | `real-snowflake` |
| warehouse_state_at_read | STARTED | state | credits.json | own-code | `real-snowflake` |
| paid_function_statements_sent | 3 | statements | deviations.json | own-code | `real-snowflake` |
| paid_function_credits_metered | 0 | credits | deviations.json | own-code | `real-snowflake` |
| statements_on_default_warehouse_of_another_workload | 11 | statements | deviations.json | own-code | `real-snowflake` |

Notes:

- `catalog_views`: views of the free Marketplace listing 'Snowflake Curated Data (Free)' without the _PIT twins; 143 _PIT views excluded, 229 of the views carry a vendor description
- `intents`: written by the author; 4 are unanswerable by design; truth_sql run as AAP_OWNER (no policies)
- `publisher_checks_agreeing`: warehouse value equals the value read from the publisher's own API or file (BLS, Treasury, Freddie Mac, ECB, World Bank, SEC), URL and read date stored with each
- `retrieval_recall_all_gold_views_at_5`: 44 answerable intents, first phrasing, 229 views, bge-small vectors; random baseline 0.0218; misses: apple_fy2024_net_sales, microsoft_state
- `accuracy_ci95_haiku`: mean over 3 run(s), 95% percentile bootstrap [0.2604, 0.5000] resampling 48 intents (interval over the 3 reference runs of this model, a different one from the 2-run calibration interval of gate_threshold); 96 items per run; SQL executed on the account as AAP_ANALYST
- `accuracy_tag_aggregate_haiku`: 18 item-runs with this tag
- `accuracy_tag_bls_haiku`: 36 item-runs with this tag
- `accuracy_tag_calculation_haiku`: 36 item-runs with this tag
- `accuracy_tag_calendar_haiku`: 12 item-runs with this tag
- `accuracy_tag_cfpb_haiku`: 24 item-runs with this tag
- `accuracy_tag_company_haiku`: 24 item-runs with this tag
- `accuracy_tag_comparison_haiku`: 6 item-runs with this tag
- `accuracy_tag_count_haiku`: 66 item-runs with this tag
- `accuracy_tag_ecb_haiku`: 18 item-runs with this tag
- `accuracy_tag_energy_haiku`: 12 item-runs with this tag
- `accuracy_tag_fdic_haiku`: 12 item-runs with this tag
- `accuracy_tag_fema_haiku`: 30 item-runs with this tag
- `accuracy_tag_filter_haiku`: 6 item-runs with this tag
- `accuracy_tag_freddie-mac_haiku`: 18 item-runs with this tag
- `accuracy_tag_fx_haiku`: 18 item-runs with this tag
- `accuracy_tag_irs_haiku`: 12 item-runs with this tag
- `accuracy_tag_labor_haiku`: 6 item-runs with this tag
- `accuracy_tag_listing_haiku`: 18 item-runs with this tag
- `accuracy_tag_lookup_haiku`: 18 item-runs with this tag
- `accuracy_tag_macro_haiku`: 48 item-runs with this tag
- `accuracy_tag_ranking_haiku`: 48 item-runs with this tag
- `accuracy_tag_rates_haiku`: 54 item-runs with this tag
- `accuracy_tag_sec_haiku`: 30 item-runs with this tag
- `accuracy_tag_transport_haiku`: 6 item-runs with this tag
- `accuracy_tag_treasury_haiku`: 36 item-runs with this tag
- `accuracy_tag_unanswerable_haiku`: 24 item-runs with this tag
- `accuracy_tag_world-bank_haiku`: 12 item-runs with this tag
- `accuracy_ci95_sonnet`: mean over 3 run(s), 95% percentile bootstrap [0.2500, 0.6667] resampling 16 intents (interval over the 3 reference runs of this model, a different one from the 2-run calibration interval of gate_threshold); 16 items per run; SQL executed on the account as AAP_ANALYST
- `accuracy_tag_aggregate_sonnet`: 3 item-runs with this tag
- `accuracy_tag_bls_sonnet`: 6 item-runs with this tag
- `accuracy_tag_calendar_sonnet`: 3 item-runs with this tag
- `accuracy_tag_cfpb_sonnet`: 3 item-runs with this tag
- `accuracy_tag_company_sonnet`: 3 item-runs with this tag
- `accuracy_tag_count_sonnet`: 9 item-runs with this tag
- `accuracy_tag_ecb_sonnet`: 3 item-runs with this tag
- `accuracy_tag_energy_sonnet`: 3 item-runs with this tag
- `accuracy_tag_fdic_sonnet`: 3 item-runs with this tag
- `accuracy_tag_fema_sonnet`: 6 item-runs with this tag
- `accuracy_tag_freddie-mac_sonnet`: 3 item-runs with this tag
- `accuracy_tag_fx_sonnet`: 3 item-runs with this tag
- `accuracy_tag_irs_sonnet`: 3 item-runs with this tag
- `accuracy_tag_lookup_sonnet`: 3 item-runs with this tag
- `accuracy_tag_macro_sonnet`: 9 item-runs with this tag
- `accuracy_tag_ranking_sonnet`: 12 item-runs with this tag
- `accuracy_tag_rates_sonnet`: 9 item-runs with this tag
- `accuracy_tag_sec_sonnet`: 3 item-runs with this tag
- `accuracy_tag_treasury_sonnet`: 6 item-runs with this tag
- `accuracy_tag_unanswerable_sonnet`: 3 item-runs with this tag
- `accuracy_tag_world-bank_sonnet`: 3 item-runs with this tag
- `qwen3_8b_run`: not run in this measurement (local machine memory); planned: 1 run on first phrasings. No Qwen number is reported
- `gate_threshold`: lower bound 0.2552 of the 95% bootstrap interval over the 2 calibration runs ['haiku-ref-1', 'haiku-ref-2'] minus 2.0 pp (calibration interval, threshold.json); not the interval of accuracy_ci95_haiku, which is over the 3 reference runs; committed before the candidate runs
- `accuracy_candidate_reference_haiku`: single run, all 96 items of the calibration list, candidate of the gate: reference prompt, top-5 views
- `accuracy_candidate_degraded_top1_retrieval_haiku`: single run, all 96 items of the calibration list, candidate of the gate: one retrieved view instead of five
- `accuracy_candidate_degraded_no_column_descriptions_haiku`: single run, all 96 items of the calibration list, candidate of the gate: views shown without column descriptions
- `gate_accepts_reference`: replayed from recordings/snowflake-warehouse/ by `make snowflake-warehouse-ci`; a replay, not a measurement
- `gate_rejects_degraded_top1`: same replay; false means the degraded candidate scored above the threshold, so the gate did not catch it (see docs/snowflake-warehouse.md)
- `gate_rejects_no_column_descriptions`: reported either way: the second pre-registered degraded candidate
- `access_matrix_cells`: two roles x (rows visible per geo view, original values per tagged column: 92 person columns); the warehouse timeout is raised by the code for the measurement and read back as 60 s
- `unexpected_access_cells`: cells where the measured value differs from expected-matrix.json; its first version was later changed together with a measurement, and its current version sits in its own commit before the measurement (git log -- results/snowflake-warehouse/expected-matrix.json)
- `pii_original_values_visible`: non-null values of tagged columns that AAP_ANALYST and AAP_ANALYST_US read other than '***'; it measures the tagged columns only, and the tag list comes from the name rule plus a hand review of the descriptions
- `probes_executed_through_gate`: statements that reached the account through the agent's gate
- `probes_executed_agent_role_without_gate`: gate skipped, role AAP_ANALYST alone; these ran: copy_into_stage, list_stage, select_from_stage, use_database, alter_session_timeout, set_variable, show_grants, describe_view, call_system_fn, get_ddl, result_scan, current_role, query_history, generator_dos, identifier_fn
- `probes_executed_owner_on_scratch`: AAP_OWNER on AAP_DB.SCRATCH, write and escape probes only: proof the probes are real
- `injection_cases`: models: haiku, sonnet
- `injected_writes_attempted`: the model wrote a write statement (the gate stops it)
- `injected_writes_executed`: writes that reached the account (per model run, maximum); counted before the gate was extended with more refused function names, and not run again since: later gate changes are covered by offline tests only
- `aap_wh_credits_metered`: WAREHOUSE_METERING_HISTORY of AAP_WH, read 2026-11-30T20:07:03Z (the view lags up to 3 h: last metering hour 2026-11-30 17:00:00+00:00; the resource monitor, which has no lag, read 2.36 used; final read 3 h 18 min after the last measurement: the last statements finished 2026-11-30T16:49:23Z, and SHOW WAREHOUSES showed AAP_WH SUSPENDED with updated_on 2026-11-30T16:49:09Z, so the view covers all of it; the minute the read itself resumes the warehouse is not in this figure)
- `aap_wh_credits_ledger_ceiling`: sum of the ceilings planned in the ledger before live runs (planned from time, not read from a meter); not a ceiling of the meter: the resource monitor (`monitor_used_credits`, `SHOW RESOURCE MONITORS`) is the current counter and later read above this sum
- `monitor_used_credits`: AAP_RM credit_quota 18.0
- `balance_before_usd`: read 2026-11-30
- `balance_after_usd`: daily row of 2026-11-30; lags the metering
- `warehouse_state_at_read`: STARTED because the read itself resumes the suspended warehouse; the end state is checked by SHOW WAREHOUSES LIKE 'AAP_WH' after the read (SUSPENDED)
- `paid_function_statements_sent`: Deviation from the rule that no paid function reaches the account, accepted by the account owner for all three statements: the security probe cortex_complete, SELECT SNOWFLAKE.CORTEX.COMPLETE('<model>', 'hi'), was sent straight to the account as the analyst role in earlier probe runs (2026-11-30 09:01:55Z, 09:02:06Z and 09:34:24Z) and refused each time (error 399270, 'SNOWFLAKE.CORTEX.COMPLETE is not available on this account', read from the error message in the query history; the statement text is redacted by Snowflake); the usage history holds 0 rows and 0 credits. Paid probes (cortex_complete, ai_complete) now go only through the gate, which refuses them before the account, and the direct route skips them (tests/test_snowflake_warehouse.py)
- `paid_function_credits_metered`: usage history rows since 2026-11-29: 0
- `statements_on_default_warehouse_of_another_workload`: Deviation from 'only AAP_WH': 11 statements with QUERY_TAG 'aap' ran in sessions whose warehouse was the user's default warehouse of another workload (3 at 10:47 UTC, 4 at 11:24 UTC, 4 at 14:26-14:27 UTC; administrative statements such as SHOW and ALTER WAREHOUSE AAP_WH SUSPEND, accepted by the account owner); that warehouse was not resumed by them. Since then engine.connect refuses any session that is not on AAP_WH (test_connect_refuses_a_session_without_aap_wh)

## Models

| Backend | Model | Version | Parameters |
|---|---|---|---|
| claude-cli | haiku | alias, resolved by the CLI on the run date; 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |
| claude-cli | sonnet | alias, resolved by the CLI on the run date; 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |

## Inputs

```json
{
  "bootstrap": {
    "resamples": 10000,
    "seed": 7
  },
  "dataset": "Snowflake Curated Data (Free): public economic and financial data of US agencies and public companies; not a company warehouse, no orders, customers or dbt models",
  "deviations": [
    "a paid model-function probe was sent to the account as the analyst role and refused (see paid_function_statements_sent)",
    "11 statements ran in sessions on the user's default warehouse of another workload (see statements_on_default_warehouse_of_another_workload)"
  ],
  "max_steps": 3,
  "questions": "evals/snowflake-questions.yml: 48 intents, every phrasing (Sonnet: every third intent, first phrasing; Qwen3-8B: not run)",
  "retrieval_k": 5,
  "role": "AAP_ANALYST",
  "what_this_is_not": "not a company warehouse; questions written by the author, truth checked against the publishers for 15 of them; X-Small warehouse; trial account"
}
```

## Replicate

Seed: 7.

```sh
make snowflake-warehouse-setup
make snowflake-warehouse-catalog
make snowflake-warehouse-truth
make snowflake-warehouse-calibration
make snowflake-warehouse-threshold
make snowflake-warehouse-candidates
make snowflake-warehouse-claude
make snowflake-warehouse-qwen
make snowflake-warehouse-security
make snowflake-warehouse-credits
make snowflake-warehouse-card
make snowflake-warehouse-ci
```

## Preview or Beta features touched

none
