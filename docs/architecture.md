# Architecture

What runs where in analytics-agent-proof, how a question and a measurement move through it, where the trust
boundaries sit, and the decisions that shaped it. Each decision links to the file and line that implements it. Nothing
here adds a result; the numbers come from the cards in `results/<module>/card.md`.

![analytics-agent-proof architecture: question, planner on Haiku, routing to a Haiku or Sonnet SQL agent, one read-only SQL gate shared by agent and MCP server, DuckDB warehouse, MCP server on AWS Lambda deployed by Terraform; measurement with evals/questions.yml, eval-gate with intervals and a CI gate, Langfuse and JSONL traces, budget ledger and result cards; Bedrock and Databricks shown as not run](img/architecture.png)

Sources: [`docs/img/architecture.dot`](img/architecture.dot) (above), [`docs/img/architecture-1200x627.dot`](img/architecture-1200x627.dot)
and [`docs/img/architecture-1080x1350.dot`](img/architecture-1080x1350.dot) (short versions). `make architecture-diagram`
renders all three to PNG and SVG; `make architecture-check` checks every anchor on this page. Grey dashed boxes are
in the code but did not run: Amazon Bedrock (0 calls) and Databricks.

## Components

| Block | What it is | Where |
|---|---|---|
| Question set | 66 intents, 157 phrasings, SQL truth computed twice (SQL and an oracle) | `evals/questions.yml:7`, `src/warehouse_data/oracle.py`, [warehouse-data.md](warehouse-data.md) |
| Planner | one Haiku call: difficulty (simple or hard) and a short plan; tables come from catalog retrieval | `src/multi_agent_routing/graph.py:115` |
| Catalog retrieval | table and metric catalog ranked by embedding; pgvector store runs only on the laptop | `src/catalog_retrieval/retrieval.py:55`, `src/catalog_retrieval/pgstore.py:9`, `deploy/pgvector/compose.yml` |
| Routing | `simple` goes to Haiku, `hard`, unparsed or a send-back goes to Sonnet | `src/multi_agent_routing/graph.py:168` |
| SQL agent | LangGraph loop: write SQL, run it through the gate, retry on error | `src/sql_agent/agent.py:24`, [sql-agent.md](sql-agent.md) |
| SQL gate | one copy for the agent and the MCP server: sqlglot parse, one SELECT, no forbidden function (`current_setting`, file readers), only warehouse tables | `src/mcp_aws/gate.py:36`, `src/sql_agent/gate.py:1` |
| Snowflake warehouse | 229 views of public data behind the gate (`dialect="snowflake"`); AAP_ANALYST role with masking and row access policies; results recorded for replay | `src/snowflake_warehouse/engine.py:99`, `src/mcp_aws/gate.py:53`, [snowflake-warehouse.md](snowflake-warehouse.md) |
| Read-only engine | DuckDB file opened `READ_ONLY`, external access off, configuration locked | `src/sql_agent/gate.py:29-34` |
| Checker | deterministic, no model; at most one send-back | `src/multi_agent_routing/graph.py:181` |
| Warehouse | synthetic DuckDB, nine tables, 90 days | `contracts/warehouse.yml`, `src/warehouse_data/build.py` |
| Identities | `analyst` and `analyst_us`: one database file each, with masks and a US row filter | `src/agent_security/identities.py:117` |
| Model door | one function for every model call: replay, claude-cli, llama.cpp, Bedrock | `aap/llm.py:165` |
| MCP server | the warehouse as tools (`tables`, `metrics`, `sql`) on AWS Lambda, Function URL with IAM auth | `src/mcp_aws/handler.py:107`, `infra/aws/main.tf:35` |
| Terraform | applies and destroys the Lambda, its role and its Function URL | `infra/aws/main.tf:60`, [mcp-aws.md](mcp-aws.md) |
| SigV4 client | signs every request to the Function URL | `src/mcp_aws/client.py:23` |
| eval-gate | N runs per model, bootstrap 95% interval, threshold from calibration runs | `src/eval_gate/stats.py:31`, `src/eval_gate/gate.py:34` |
| CI gate | replays recordings on every pull request, no model, no secret | `src/eval_gate/gate.py:64`, `.github/workflows/eval-gate.yml:16` |
| Tracer | JSONL spans with masking | `aap/trace.py:21` |
| Langfuse export | the same spans to Langfuse Cloud, read back and compared | `src/tracing_cost/export.py:130`, `src/tracing_cost/run.py:60` |
| Budget ledger | append-only plan and result lines per module; a step over its limit is refused | `aap/budget.py:38`, `aap/budget.py:110` |
| Result cards | one `card.md` per module, checked against `cards/schema.json` | `aap/card.py:153`, [replication.md](replication.md) |
| Bedrock (not run) | backend and IAM policy exist, 0 calls | `aap/llm.py:24`, `src/sql_agent/agent.py:168`, `infra/iam/bedrock-invoke-nova.json` |
| Databricks (not run) | a ledger line and limit only | `aap/budget.py:38` |

## Two flows

**Question path** (solid arrows). A business question enters the graph. The planner (Haiku) writes a difficulty and a
plan; retrieval supplies the tables. The route sends simple questions to Haiku and the rest to Sonnet
(`src/multi_agent_routing/graph.py:168`). The SQL agent writes one query, the gate checks it, the read-only engine runs
it on the DuckDB warehouse, and the answer carries its SQL and rows. The checker can send a result back to Sonnet once
(`src/multi_agent_routing/graph.py:185`). The same warehouse is also served as an MCP server on Lambda, deployed by
Terraform and reached with signed requests (`src/mcp_aws/client.py:23`).

**Measurement path** (dashed arrows). `evals/questions.yml` feeds repeated runs of the agent. eval-gate turns accuracy
into a 95% bootstrap interval and a threshold, and CI replays recordings against that threshold
(`src/eval_gate/gate.py:64`). Every model call passes the budget ledger (`aap/budget.py:110`) and writes spans to JSONL
and Langfuse Cloud; each module ends in a result card, and `make cards-check` reads it back
(`aap/card.py:153`).

## Trust boundaries

| Boundary | What crosses it | Control today |
|---|---|---|
| Laptop to Claude subscription | prompts and answers through `claude -p`; no invoice per question | tools off for the call (`aap/llm.py:142`), ledger counts calls (`aap/budget.py:38`) |
| Agent to warehouse | model-written SQL | gate (`src/mcp_aws/gate.py:36`), then a READ_ONLY file with external access off (`src/sql_agent/gate.py:29-34`) |
| Identity to data | which rows and columns a person sees | masks and the US filter are applied when each identity's file is built, not by the prompt (`src/agent_security/identities.py:29`) |
| Laptop to AWS | MCP requests to the Function URL | `AWS_IAM` on the URL (`infra/aws/main.tf:60`), the same gate in the handler (`src/mcp_aws/gate.py:36`); the deployed Lambda still runs the earlier gate ([mcp-aws.md](mcp-aws.md)) |
| Laptop to Langfuse Cloud | spans, tokens, USD | masker removes account ids, keys, user paths and emails (`aap/mask.py:26`) before JSONL and export (`aap/trace.py:60`) |
| CI | replayed recordings only | a request with no recording fails (`aap/llm.py:177`) |

## Decisions

### ADR 1: Read-only by two layers, not by the prompt
**Decision.** The gate lets through exactly one SELECT-like statement over named warehouse tables
(`src/mcp_aws/gate.py:36`, the one copy the MCP server also uses), and the engine is opened `READ_ONLY` with external access off
(`src/sql_agent/gate.py:29-34`). The statement that runs is re-parsed from the checked text (`src/sql_agent/gate.py:69`).
**Consequence.** The gate refuses writes before the engine sees them, so executed writes are zero by construction; the measured quantity is the forbidden statements refused: 0 of 28 executed through the gate (`results/agent-security/card.md`).

### ADR 2: Masks and row filters live in the data, not in the agent
**Decision.** Each identity gets its own database file built with masks and a row filter
(`src/agent_security/identities.py:117`, `src/agent_security/identities.py:29`).
**Consequence.** A prompt injection cannot widen access; the card reports 0 unexpected access cells for two identities.

### ADR 3: A cheap planner routes between two models
**Decision.** One Haiku call decides difficulty; simple goes to Haiku, everything uncertain goes to Sonnet
(`src/multi_agent_routing/graph.py:115`, `src/multi_agent_routing/graph.py:168`).
**Consequence.** 61% of questions went to Haiku at 40% of list-price cost, accuracy +1.5 pp (95% CI -5.05 to +7.58 pp) on the
registered strict scorer: not worse by more than the margin, not shown better. The post-hoc lenient scorer gives -3.5 pp
(CI -10.61 to +2.53 pp), 0.6 pp past the margin.

### ADR 4: Deterministic checker, one send-back
**Decision.** The checker uses no model and sends a suspicious result back at most once
(`src/multi_agent_routing/graph.py:181`, `src/multi_agent_routing/graph.py:185`).
**Consequence.** Cost and latency stay bounded; the first result is kept when the second try fails.

### ADR 5: Replay in CI, so the gate needs no model or secret
**Decision.** `complete()` answers from `recordings/` in replay mode and fails on a missing key
(`aap/llm.py:165`, `aap/llm.py:177`); the pull-request gate runs `make eval-gate-ci` (`.github/workflows/eval-gate.yml:16`).
**Consequence.** CI checks the code, not a model; the cards say so (`docs/replication.md`). The gate rejects the
table-names-only prompt but passes the prompt without descriptions ([eval-gate.md](eval-gate.md)).

### ADR 6: Threshold from an interval, written before the candidates
**Decision.** The threshold is the lower 95% bound of the calibration runs minus a margin, written once
(`src/eval_gate/gate.py:16`, `src/eval_gate/gate.py:34`), with a bootstrap interval (`src/eval_gate/stats.py:31`).
**Consequence.** A prompt is judged against a number fixed before it was seen.

### ADR 7: A budget ledger that refuses, not warns
**Decision.** Each module has limits and an append-only ledger; a step whose ceiling crosses the limit raises
(`aap/budget.py:38`, `aap/budget.py:110`).
**Consequence.** Bedrock stayed at 0 calls because the credit was $0.00 and the code refuses the call
(`src/sql_agent/agent.py:168`); Claude on a subscription is counted in calls, not dollars.

### ADR 8: The MCP server is Lambda behind IAM, deployed and destroyed in one run
**Decision.** Terraform creates the function and a Function URL with `AWS_IAM` (`infra/aws/main.tf:35`,
`infra/aws/main.tf:60`); the client signs with SigV4 (`src/mcp_aws/client.py:23`); the handler calls the same read-only
gate (`src/mcp_aws/gate.py:36`).
**Consequence.** 61 of 61 questions equal the SQL truth, 0 of 24 probes executed, p50 397 ms; nothing stays running. The card describes the gate deployed on 2026-11-29,
which predates the shared one; the Lambda has not been redeployed.

### ADR 9: A real warehouse behind the same gate, policies native to Snowflake
**Decision.** The gate takes a dialect (`src/mcp_aws/gate.py:53`); `SnowflakeWarehouse` runs checked SQL as a role that can only
`SELECT` on 229 views, and masking and row access policies are attached to those views in `infra/snowflake/setup.sql`
(`src/snowflake_warehouse/setup.py:23`). Live results are saved by `(role, SQL)` so CI replays them without an account
(`src/snowflake_warehouse/engine.py:146`).
**Consequence.** The agent never sees the whole catalog (about 125k tokens): it gets the top 5 views of a retriever
(`src/snowflake_warehouse/retrieval.py:1`). The dataset is public economic data, not a company warehouse; the card says so
(`results/snowflake-warehouse/card.md`).
