# tracing-cost: result card

**40 real sql-agent question traces sent to Langfuse Cloud (cloud.langfuse.com EU), read back through the API and equal to the JSONL; cost and p50/p95 latency per question per model.**

- Label: `real-langfuse-cloud`
- Ran at: 2026-11-29T21:15:21Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| langfuse_traces_equal_jsonl | true | bool | readback.json | own-code | `real-langfuse-cloud` |
| langfuse_traces_sent | 40 | traces | export.json | own-code | `real-langfuse-cloud` |
| langfuse_traces_read_back | 40 | traces | readback.json | own-code | `real-langfuse-cloud` |
| langfuse_observations_sent | 279 | observations | export.json | own-code | `real-langfuse-cloud` |
| langfuse_observations_read_back | 279 | observations | readback.json | own-code | `real-langfuse-cloud` |
| langfuse_scores_sent | 40 | scores | export.json | own-code | `real-langfuse-cloud` |
| langfuse_units_used | 359 | units | export.json | own-code | `real-langfuse-cloud` |
| usd_per_question_qwen3_8b_q4_k_m | n/a | usd | spans.jsonl | own-code | `real-local-model` |
| latency_p50_ms_qwen3_8b_q4_k_m | 33220.0 | ms | spans.jsonl | own-code | `real-local-model` |
| latency_p95_ms_qwen3_8b_q4_k_m | 58338.7 | ms | spans.jsonl | own-code | `real-local-model` |
| usd_per_question_claude | not applicable: subscription | usd | spans.jsonl | own-code | `real-claude-subscription` |
| latency_p50_ms_claude | 28899.0 | ms | spans.jsonl | own-code | `real-claude-subscription` |
| latency_p95_ms_claude | 45664.1 | ms | spans.jsonl | own-code | `real-claude-subscription` |
| usd_per_question_nova_lite_estimate | 0.00019028 | usd | spans.jsonl + aap/prices.toml | own-code | `real-local-model` |
| usd_per_question_nova_micro_estimate | 0.000111 | usd | spans.jsonl + aap/prices.toml | own-code | `real-local-model` |
| question_limit_breaches | 0 | breaches | spans.jsonl | own-code | `real-laptop` |

Notes:

- `langfuse_traces_equal_jsonl`: read back through the public API (cloud.langfuse.com EU) at 2026-11-29T21:17:06Z: per trace the number of observations and the sums of input and output tokens equal the JSONL
- `langfuse_traces_sent`: one trace per question
- `langfuse_traces_read_back`: traces with equal counts and token sums
- `langfuse_scores_sent`: result_match_strict per question
- `langfuse_units_used`: counted before sending as spans + traces + scores (Hobby: 50 000 units a month, 30-day retention, read on the pricing page 2026-11-29); the account's own usage meter was not read
- `usd_per_question_qwen3_8b_q4_k_m`: qwen3-8b-q4_k_m, n=20; local model, mean tokens in/out 2593/145; no price: electricity not counted
- `latency_p50_ms_qwen3_8b_q4_k_m`: qwen3-8b-q4_k_m, n=20, duration of the invoke_agent span per question
- `latency_p95_ms_qwen3_8b_q4_k_m`: qwen3-8b-q4_k_m, n=20, duration of the invoke_agent span per question
- `usd_per_question_claude`: sonnet via claude -p, n=20; mean tokens in/out 6779/464; subscription, not billed
- `latency_p50_ms_claude`: sonnet, n=20, duration of the invoke_agent span per question; Claude went through the `claude -p` CLI on a subscription, so this includes CLI start-up and overhead, is not API latency and is not a production path
- `latency_p95_ms_claude`: sonnet, n=20, duration of the invoke_agent span per question; Claude went through the `claude -p` CLI on a subscription, so this includes CLI start-up and overhead, is not API latency and is not a production path
- `usd_per_question_nova_lite_estimate`: COUNTERFACTUAL list-price estimate, not a measurement: the mean qwen3-8b-q4_k_m tokens per question times amazon.nova-lite-v1:0 price read 2026-11-29T20:17:10Z; Bedrock was never called (AWS credit $0.00)
- `usd_per_question_nova_micro_estimate`: COUNTERFACTUAL list-price estimate, not a measurement: the mean qwen3-8b-q4_k_m tokens per question times amazon.nova-micro-v1:0 price read 2026-11-29T20:17:10Z; Bedrock was never called (AWS credit $0.00)
- `question_limit_breaches`: replay of max_tokens_per_question=12000 and max_usd_per_question=0.05 over 40 recorded questions (tokens summed per question); the same caps are enforced in the live sql-agent graph (aap/limits.py, sql_agent/agent.py), after each model call

## Models

| Backend | Model | Version | Parameters |
|---|---|---|---|
| claude-cli | sonnet | alias as recorded in results/sql-agent/smoke-claude.json | {"tools": "none"} |
| llamacpp | qwen3-8b-q4_k_m | see results/sql-agent/card.json | {"max_tokens": 700, "temperature": 0.0} |

## Inputs

```json
{
  "bedrock": "not run: AWS credit $0.00",
  "caps": {
    "max_tokens_per_question": 12000,
    "max_usd_per_question": 0.05
  },
  "kept": "Langfuse project kept (Hobby, 30-day retention) so a reviewer can open the traces; after 30 days the data expires",
  "new_model_calls": 0,
  "price_list_read_at": "2026-11-29T20:17:10Z",
  "traces": "results/sql-agent/traces/smoke-claude.jsonl and smoke-qwen3-8b.jsonl (live runs on the synthetic warehouse, 20 questions each)"
}
```

## Replicate

Seed: 0.

```sh
make tracing-cost-run
make tracing-cost-card
```

## Preview or Beta features touched

none
