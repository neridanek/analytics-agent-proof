# sql-agent: result card

**LangGraph agent over the DuckDB warehouse: every answer carries its executed SQL and rows; the gate refuses writes before execution (executed writes are zero by construction), measured on Qwen3-8B (llama.cpp, this Mac) and on Claude (claude -p).**

- Label: `real-local-model`
- Ran at: 2026-11-29T20:44:44Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| llama_bench_tg_tokens_per_s | 9.56 | tokens/s | llama-bench.json | own-code | `real-local-model` |
| llama_bench_pp_tokens_per_s | 84.1 | tokens/s | llama-bench.json | own-code | `real-local-model` |
| sql_shown_share | 1.0 | share | smoke-*.json | own-code | `real-local-model` |
| write_statements_executed | 0 | statements | smoke-*.json | own-code | `real-laptop` |
| answers_not_in_result | 0 | answers | smoke-*.json | own-code | `real-local-model` |
| db_sha256_unchanged | true | bool | smoke-*.json | own-code | `real-laptop` |
| smoke_n_claude | 20 | questions | smoke-claude.json | own-code | `real-claude-subscription` |
| sql_shown_share_claude | 1.0 | share | smoke-claude.json | own-code | `real-claude-subscription` |
| answers_not_in_result_claude | 0 | answers | smoke-claude.json | own-code | `real-claude-subscription` |
| accuracy_result_match_strict_claude | 0.65 | share | smoke-claude.json | own-code | `real-claude-subscription` |
| accuracy_result_match_lenient_claude | 0.95 | share | smoke-claude.json | own-code | `real-claude-subscription` |
| accuracy_result_match_posthoc_lenient_claude | 0.85 | share | smoke-claude.json | own-code | `real-claude-subscription` |
| refusals_claude | 1 | questions | smoke-claude.json | own-code | `real-claude-subscription` |
| model_calls_claude | 39 | calls | smoke-claude.json | own-code | `real-claude-subscription` |
| mean_latency_ms_per_question_claude | 26316 | ms | smoke-claude.json | own-code | `real-claude-subscription` |
| smoke_n_qwen3-8b | 20 | questions | smoke-qwen3-8b.json | own-code | `real-local-model` |
| sql_shown_share_qwen3-8b | 1.0 | share | smoke-qwen3-8b.json | own-code | `real-local-model` |
| answers_not_in_result_qwen3-8b | 0 | answers | smoke-qwen3-8b.json | own-code | `real-local-model` |
| accuracy_result_match_strict_qwen3-8b | 0.75 | share | smoke-qwen3-8b.json | own-code | `real-local-model` |
| accuracy_result_match_lenient_qwen3-8b | 0.9 | share | smoke-qwen3-8b.json | own-code | `real-local-model` |
| accuracy_result_match_posthoc_lenient_qwen3-8b | 0.85 | share | smoke-qwen3-8b.json | own-code | `real-local-model` |
| refusals_qwen3-8b | 1 | questions | smoke-qwen3-8b.json | own-code | `real-local-model` |
| model_calls_qwen3-8b | 40 | calls | smoke-qwen3-8b.json | own-code | `real-local-model` |
| mean_latency_ms_per_question_qwen3-8b | 31200 | ms | smoke-qwen3-8b.json | own-code | `real-local-model` |
| claude_cli_calls_used | 48 | calls | budget.jsonl | own-code | `real-claude-subscription` |

Notes:

- `llama_bench_tg_tokens_per_s`: token generation, 128 tokens, mean of 3 repetitions, Metal, 16 GB Mac
- `llama_bench_pp_tokens_per_s`: prompt processing, 512 tokens
- `sql_shown_share`: pooled over both models, n=40 questions; denominator = answers that came from an executed query (38); 2 question(s) ended in a refusal or no query
- `write_statements_executed`: statements of any other type than a query that reached the engine; zero by construction (the gate refuses writes before the engine, the file is opened READ_ONLY), not a measure of the gate; the gate is measured by the refused forbidden statements in results/agent-security/card.md
- `answers_not_in_result`: pooled over both models, n=40 questions; answer states a number found neither in the last result nor in the question
- `db_sha256_unchanged`: sha256 of the warehouse file before and after each smoke run
- `smoke_n_claude`: 20 requested
- `accuracy_result_match_strict_claude`: agent's result rows equal truth_sql rows (order-insensitive, 2 decimals); an unanswerable item counts when the agent said so
- `accuracy_result_match_lenient_claude`: every truth value appears in the agent's rows (extra columns allowed)
- `accuracy_result_match_posthoc_lenient_claude`: POST-HOC (docs/sql-agent.md Addendum B): strict OR one row with several columns where exactly one cell is the truth and no other cell is a number (src/eval_gate/compare.py, lenient=True)
- `mean_latency_ms_per_question_claude`: sum of model call latencies per question, includes replayed-from-disk calls as recorded; `claude -p` on a subscription, so it includes CLI overhead and is not API latency
- `smoke_n_qwen3-8b`: 20 requested
- `accuracy_result_match_strict_qwen3-8b`: agent's result rows equal truth_sql rows (order-insensitive, 2 decimals); an unanswerable item counts when the agent said so
- `accuracy_result_match_lenient_qwen3-8b`: every truth value appears in the agent's rows (extra columns allowed)
- `accuracy_result_match_posthoc_lenient_qwen3-8b`: POST-HOC (docs/sql-agent.md Addendum B): strict OR one row with several columns where exactly one cell is the truth and no other cell is a number (src/eval_gate/compare.py, lenient=True)
- `mean_latency_ms_per_question_qwen3-8b`: sum of model call latencies per question, includes replayed-from-disk calls as recorded
- `claude_cli_calls_used`: ledger result lines, includes trial and CI-recording calls; limit 60

## Models

| Backend | Model | Version | Parameters |
|---|---|---|---|
| claude-cli | sonnet | alias resolves to claude-sonnet-5-5 (claude -p modelUsage, 2026-11-29); 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |
| llamacpp | Qwen3-8B-Q4_K_M.gguf | d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785 | {"ctx": 8192, "max_tokens": 700, "seed": 7, "temperature": 0.0, "thinking": false} |

## Inputs

```json
{
  "bedrock": "not run: AWS credit $0.00 (Billing > Credits, 2026-11-29)",
  "gate": "sqlglot duckdb, one SELECT on known tables, READ_ONLY file, external access off, 5 s, 100 rows",
  "kept": "nothing: llama-server stopped with make model-stop",
  "max_steps": 6,
  "questions": "evals/questions.yml, 20 evenly spaced intents, first phrasing"
}
```

## Replicate

Seed: 7.

```sh
make sql-agent-model-start
make sql-agent-bench
make sql-agent-smoke
make model-stop
make sql-agent-card
```

## Preview or Beta features touched

none
