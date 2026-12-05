# tracing-cost

Exports `aap.trace` JSONL spans to Langfuse Cloud, reads them back through the public API, and builds the USD and
latency table per question. Card: `results/tracing-cost/card.md` (label `real-langfuse-cloud`).

## What ran (2026-11-29)

- Input: the 40 live questions of the sql-agent smoke (20 on Claude through `claude -p`, 20 on Qwen3-8B on this Mac),
  asked on the synthetic warehouse. `results/tracing-cost/spans.jsonl` is their combined spans. This module made no
  model call (0 `claude -p` calls, 0 Bedrock calls).
- aap.trace wrote one trace id per run; `export.split_questions` gives each question its own trace id
  (sha256 of trace id and root span id) before sending. The original id stays in the span metadata.
- Sent: 40 traces, 279 observations, 40 scores (`result_match_strict` from the sql-agent smoke files), 359 units
  counted before sending (Hobby plan: 50 000 units a month, 30-day retention, 30 requests a minute on the
  Observations API v2, as read on the Langfuse pricing page on 2026-11-29). Ledger: `results/tracing-cost/budget.jsonl`.
- Read back (`readback.compare`): per trace the number of observations and the sums of input and output tokens
  equal the JSONL; tokens are counted on model-call spans only, because the root span repeats them.
- Cost: Claude has no USD ("not applicable: subscription"), its tokens are in the note. The local model has none
  either. The Nova rows are a counterfactual list-price estimate on the Qwen3-8B tokens, not a measurement.
- Limits: `aap.limits.QuestionLimits` (caps `DEFAULT_CAPS`: 12 000 tokens and $0.05 a question) is replayed over the
  recorded spans (0 breaches) and is also enforced in the live sql-agent graph: `Agent._model_span` in
  `src/sql_agent/agent.py` charges every model call and a question over a cap stops with `QuestionLimitExceeded`; `ask`
  returns it as a record with `answerable: false` and an `aborted` field naming the limit, the amount used and the cap.
  The check runs after a call, so the call that crosses the cap has been made and billed; no further call follows.
  `tests/test_sql_agent.py::test_question_over_the_token_cap_is_stopped_with_an_explicit_status` shows the stop on
  recorded answers (`AAP_LLM=recorded`, no model call). USD is charged only for models in `aap/prices.toml`; local and
  subscription models have a token cap only.
- Latency of Claude: those calls went through the `claude -p` CLI on a subscription (`aap/llm.py:142`, `_claude_cli`),
  so every latency figure includes CLI start-up and overhead and is not API latency. That is not a production path; the
  Qwen3-8B latency is a 16 GB laptop on Metal.

## Files

- `src/tracing_cost/export.py`: units, ledger plan, send with `langfuse` 5.2.0. Original start and end times are
  kept (see the module docstring for the three private SDK members that makes necessary).
- `src/tracing_cost/readback.py`: `Langfuse.iter_observation_pages` (GET `/api/public/v2/observations`).
- `src/tracing_cost/cost.py`: USD per question and p50 / p95 of the question's root-span duration per model.
- `aap/limits.py`: `max_tokens_per_question` and `max_usd_per_question`, breaches recorded (OWASP LLM10); `src/tracing_cost/limits.py` re-exports it.
- `src/tracing_cost/keys.py`: keys from the macOS keychain, service `aap-langfuse`. Never a file.
- `src/tracing_cost/run.py`: `make tracing-cost-run` (live, needs the keychain) and `make tracing-cost-card` (offline).

CI never calls Langfuse: tests use an in-memory span exporter and a mock HTTP transport, and the card is rebuilt
offline from the committed `export.json` and `readback.json`.
