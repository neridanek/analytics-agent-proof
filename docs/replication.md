# Replication: what runs offline, what ran for real, what a card carries

## Offline (what CI runs)

```sh
AAP_LLM=recorded make venv test lint cards-check
```

Needs Python 3.11 or newer (`make venv PYTHON=python3.12` picks the interpreter). No account, no key, no model.
`AAP_LLM=recorded` is also the default when the variable is unset: model calls are answered from
`recordings/<module>/<run>.jsonl`, and a request with no saved answer raises `RecordingMissing` instead of falling
back to another model. Changing a prompt or a graph changes the keys, so the answers have to be recorded again with
a real model.

## Recorded answers are not a measurement

A row labelled `recorded` is a replay of saved model answers. It proves the harness is deterministic and the gate
works; it does not say how accurate a model is. `aap/card.py` refuses a `recorded` or `local` row that carries a
model accuracy. Only rows with a `real-*` label are measurements:

| Label | Meaning |
|---|---|
| `real-laptop` | code and engine on this machine, no model, no cloud |
| `real-local-model` | llama.cpp (llama-server, Metal) on this machine |
| `real-bedrock` | Amazon Nova on Amazon Bedrock, paid from AWS credit |
| `real-claude-subscription` | Claude through `claude -p` on a Claude Code subscription; cost is "not applicable: subscription" |
| `real-langfuse-cloud` | traces sent to and read back from Langfuse Cloud |
| `real-aws` | Terraform apply and destroy, Lambda, in a real account |
| `real-databricks-trial` | a Databricks trial workspace |
| `real-snowflake` | queries executed on a Snowflake account (trial, X-Small warehouse); credits read from the account meters. Offline, the SQL results replay from `recordings/snowflake-warehouse/sql/` |

## Recording a run with a real model

```sh
AAP_LLM=<llamacpp|bedrock|claude-cli> AAP_RECORD=1 <module run target>
```

Every answer is appended to `recordings/<module>/<run>.jsonl` under `sha256(backend, model, canonical messages,
tool schema, parameters)` and masked by `aap/mask.py` first. Bedrock calls use the profile `aap-bedrock` in
`us-east-1`; credentials live in `~/.aws` only. Langfuse keys live in the macOS keychain, never in a file.

## Running a local model

`make <module>-model-start` (agent-security, eval-gate, sql-agent) starts `llama-server` with the GGUF in `GGUF`
(default `~/models/Qwen3-8B-Q4_K_M.gguf`, about 5 GB, `-ngl 99`). Before it starts, `python -m aap.memcheck --gguf <path>`
exits 1 when free memory is below 1.3 x the GGUF size or swap is more than 50% used (macOS: `memory_pressure` and
`sysctl vm.swapusage`; Linux: `/proc/meminfo`). A reading it cannot take is a warning, not a block. Close other apps,
or set `AAP_SKIP_MEMCHECK=1` to start anyway.

## Budget

Each step that spends credit, subscription calls or a service limit is planned in
`results/<module>/budget.jsonl` (`aap.budget.Ledger`) before it runs. The file is append-only. Bedrock ceilings use
`aap/prices.toml`, read from the AWS Price List for us-east-1 on 2026-11-29. Nothing is paid in cash: a step that
would cross the module limit raises `BudgetExceeded` and the module stops and reports.

## Preview and Beta features

Code that uses a Preview or Beta feature stays in the repo; its numbers do not. A row whose status is not `GA` or
`own-code` carries `"value": "withheld"` and the feature is named in `preview_features_used`
(`cards/schema.json`, `aap/card.py`). The status is read from the service's documentation page on the run day.

## What a card carries

| Field | Content |
|---|---|
| `label` | one real-* label for the headline |
| `inputs` | data size, seed, prompts, limits, and under `kept` what stays after the run, with the reason |
| `results[]` | `metric`, `value`, `unit`, `source` (file, API or table), `status`, `label`, optional `note` |
| `models[]` | backend, model id, version or GGUF sha256, parameters |
| `replication` | the exact commands and the seed |

Missing data is written as `n/a` in `note`, never estimated. `card.md` is rendered from `card.json`; do not edit it.

## Snowflake admin commands

Every administrative statement on the Snowflake account (setup, policies, warehouse settings, checks of the monitor and the meters) goes through the `aap-admin` connection only (`-c aap-admin`, warehouse `AAP_WH`). Never use another connection of the same CLI config for it: a statement sent that way runs in someone else's session and warehouse.

The access matrix (`make snowflake-warehouse-security`) counts whole views, and the warehouse `AAP_WH` has its own 60 s statement timeout, which wins over the session's 600 s. The code therefore raises the warehouse timeout to 600 s for the measurement and sets it back to 60 s, reading `SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN WAREHOUSE AAP_WH` at the end and failing if it is not 60 (`security.raised_warehouse_timeout`); no manual `ALTER` is needed, and the two values are stored in `access-matrix.json`. After any session on the account: `ALTER WAREHOUSE AAP_WH SUSPEND` and `SHOW WAREHOUSES LIKE 'AAP_WH'` must read SUSPENDED.

## Privacy

Account ids, access keys, Langfuse keys, home paths and e-mail addresses outside the `example.*` domains are
removed by `aap/mask.py` before anything is written. Data in the main (DuckDB) warehouse is synthetic (`example.com`,
`+1-555-01xx`). The `snowflake-warehouse` module is the exception: its data is real public data of US agencies and public
companies (the free Marketplace listing), including names and addresses of real people and firms; the roles that the agent
uses read those columns as `***`, and the recordings of the agent's queries keep the masked values. `tests/test_zero_traces.py` fails the build if a name of an employer, a client or a private tool
slips into a tracked file.
