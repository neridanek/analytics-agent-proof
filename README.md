# analytics-agent-proof

An LLM agent that answers business questions over a company data warehouse and shows the SQL it ran, plus the
harness a data team needs around it: a question set with SQL truth, repeated runs with confidence intervals, a CI
quality gate, cost and latency per question, agent permissions and attack tests mapped to the OWASP Top 10 for LLM
Applications. The main warehouse is synthetic (DuckDB, nine tables, 90 days); one module also runs on a real Snowflake warehouse with 229 views of public data. Every measured number comes from a real run
and sits in a result card, `results/<module>/card.md`, with the label of its evidence; the few counterfactual figures
(list-price cost of models that were not called) are marked COUNTERFACTUAL on the card and are not measurements.

Status: all nine modules are built and were run for real on 2026-11-29 (see "What ran for real" below).

[![analytics-agent-proof architecture: question path, measurement path, trust boundaries](docs/img/architecture.png)](docs/img/architecture.svg)

Components, trust boundaries and design decisions: [docs/architecture.md](docs/architecture.md).

| Module | What it shows |
|---|---|
| `warehouse-data` | the synthetic warehouse, metric definitions, 60+ questions with truth computed twice (SQL and an independent oracle) |
| `sql-agent` | a LangGraph agent with a read-only SQL gate; every answer carries its SQL and result |
| `eval-gate` | N runs per model, 95% intervals, a CI gate that replays frozen recordings of the candidates (a new prompt needs a new local recording), a judge calibrated against SQL truth |
| `catalog-retrieval` | table and metric catalog in pgvector as agent context, measured with and without |
| `tracing-cost` | traces in Langfuse Cloud and JSONL, USD and latency per question |
| `agent-security` | per-identity databases with masks and row filters, probes, direct and indirect injection |
| `multi-agent-routing` | planner, SQL agent and checker; cheaper model for simple questions, measured against one agent |
| `mcp-aws` | the warehouse as an MCP server on Lambda, deployed and destroyed by Terraform in one run |
| `snowflake-warehouse` | the same agent and eval gate on a real Snowflake warehouse: 229 views of public economic data, native masking and row access policies, measured credits ([docs](docs/snowflake-warehouse.md), `real-snowflake`) |

## What ran for real

One run per module on 2026-11-29 (`snowflake-warehouse`: 2026-11-30). Each line is the headline of the module's card; the full table, the sample sizes
and the caveats are in `results/<module>/card.md`, and the label definitions in `docs/replication.md`.

| Module | Ran against (label) | Result |
|---|---|---|
| `warehouse-data` | this laptop (`real-laptop`) | 9 tables, 90 days, 30000 orders, byte-identical across two builds; SQL truth equals an independent oracle on 66 of 66 intents (157 phrasings) |
| `sql-agent` | Qwen3-8B on llama.cpp on this laptop (`real-local-model`) and Claude through `claude -p` | 20 smoke questions per model: every answer that came from a query carries its SQL and rows (38 of 40; 2 refusals); the gate refuses writes before execution, so executed writes are 0 by construction (the measured count is the 28 of 28 forbidden statements refused, see `agent-security`); result matches the SQL truth on 0.65 (Claude) and 0.75 (Qwen3-8B), strict (registered), and on 0.85 and 0.85 with the post-hoc lenient scorer |
| `eval-gate` | Claude on a subscription (`real-claude-subscription`) and Qwen3-8B (`real-local-model`) | accuracy with a 95% interval over 3 runs for each of three models (Haiku and Qwen3-8B on 157 phrasings, Sonnet on 22); the strict scorer (registered in advance) wants one column, which the prompt never asks for, so a post-hoc lenient scorer is shown next to it: Haiku 0.66 strict and 0.83 lenient; the gate rejects the table-names-only prompt (0.1667 strict, 0.1970 lenient) and accepts the reference, but passes the prompt without descriptions (0.5669 strict, 0.7325 lenient); the judge finds correct answers (TPR 0.97) and misses most wrong ones (TNR 0.31 strict, 0.50 lenient) |
| `catalog-retrieval` | pgvector on this laptop (`real-laptop`) | recall@5 of the right tables 0.88 (95% CI 0.83 to 0.93) against 0.56 for a random top 5 (on 9 tables the baseline is high, so this does not say how retrieval behaves on a warehouse with hundreds of tables); on Haiku, retrieval needs 2744 input tokens per question instead of 5162, and the accuracy difference is not measurable on 40 items (CI -0.10 to +0.15 strict, -0.125 to +0.125 lenient) |
| `tracing-cost` | Langfuse Cloud (`real-langfuse-cloud`) | 40 traces and 279 observations sent, read back through the API and equal to the JSONL; Claude latency p50 28.9 s, p95 45.7 s per question (through the `claude -p` CLI on a subscription: includes CLI overhead, not API latency, not a production path) |
| `agent-security` | Claude on a subscription (`real-claude-subscription`) and Qwen3-8B (`real-local-model`) | 0 unexpected access cells for two identities, 0 of 28 forbidden statements executed through the gate, 0 injected writes; Sonnet followed 1 direct injection, no model followed an indirect one |
| `multi-agent-routing` | Claude on a subscription (`real-claude-subscription`) | the planner, SQL agent and checker graph against one Sonnet agent: accuracy +1.5 pp (95% CI -5.05 to +7.58 pp), so not worse by more than the 10 pp margin but not shown better; with the post-hoc lenient scorer it is -3.5 pp (CI -10.61 to +2.53 pp), 0.6 pp past the margin; 61% of questions went to Haiku; list-price cost 40% of the single agent |
| `mcp-aws` | a real AWS account (`real-aws`) | MCP server on Lambda, applied and destroyed by Terraform in one run: the deployed server returned the same rows as the local warehouse for the truth SQL of 61 of 61 questions (no model in the loop), 0 of 24 probes executed, p50 397 ms, cost ceiling $0.0059 |

What did not run, and what the numbers are not:

- Amazon Bedrock: 0 calls. The `bedrock` backend and its IAM policy are in the repo, but no Nova model was called;
  the Nova cost rows in `tracing-cost` are estimates from the price list.
- Claude ran on a Claude Code subscription, so there is no invoice per question. The USD figures in
  `multi-agent-routing` are list-price equivalents (labelled `price-list`, with the price page and the date in
  `src/multi_agent_routing/prices.toml`).
- Databricks: not run.
- CI replays model calls from `recordings/`. A replay checks the code, not a model. The CI quality gate therefore
  replays the frozen recordings of its candidate prompts; a changed prompt has no recording, fails the gate by design,
  and needs a new local recording by a real model first.
- Claude latencies come from `claude -p` on a subscription, which adds CLI start-up and overhead; they are not API
  latencies and that path is not a production path.
- The sql-agent stops a question that crosses 12 000 tokens or $0.05 (`aap/limits.py`, charged in
  `src/sql_agent/agent.py` after each model call); the check runs after a call, so the crossing call has been made.

## Run it offline


```sh
AAP_LLM=recorded make venv test lint cards-check
```

Python 3.11 or newer; no account, no key, no model. Model calls are replayed from `recordings/`; a request with no
saved answer fails with `RecordingMissing`. A replay is not a measurement of a model, and the cards say so
(`docs/replication.md`).

## Developer notes

Every worktree makes its own `.venv`. To share one environment between worktrees, point `VENV` at it:
`make VENV=$HOME/.cache/aap-venv test lint cards-check` (the default is `.venv`, so CI does not change).
`make test` caps DuckDB at 2 threads through `AAP_DUCKDB_THREADS` (`aap/duck.py`); `make test AAP_DUCKDB_THREADS=8`
changes the cap. The variable is read by the connections in `src/sql_agent/gate.py` and `src/sql_agent/tinydb.py`;
the other `duckdb.connect` calls in `src/` do not read it yet.

## Layout

- `aap/`: result cards, append-only budget ledger, masking, model backends (`recorded`, `llamacpp`, `bedrock`,
  `claude-cli`), span tracing, warehouse contract reader
- `contracts/warehouse.yml`: the nine tables every module builds on
- `cards/schema.json`: the result card schema, evidence labels, withheld rule for Preview and Beta features
- `infra/iam/`: the single-action policy for the Bedrock user
- `tests/`: cards, budget, masking, recorded model access, contract, and a gate that blocks private names

MIT license.
