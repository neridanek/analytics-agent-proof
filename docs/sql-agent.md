# sql-agent

A LangGraph agent over the DuckDB warehouse. A business question goes in; the answer comes out with the exact SQL
that produced it and the result rows. The SQL and rows in the output are the harness's record of what ran, not the
model's claim about it.

## Graph

`schema` (tables, columns, tags from `contracts/warehouse.yml`, metric definitions from `semantics/metrics.yml` when
the file exists) -> `write_sql` (model returns `{"sql": ...}` or `{"sql": null, "reason": ...}`) -> `execute`
(through the gate) -> `answer` (model returns `{"answer", "explanation", "answerable"}` from the executed result).
A gate or engine error goes back to `write_sql` as text; at most 6 tries, then the answer is "could not answer" with
no SQL. A refusal or exhausted tries costs no answer call. Every node writes a span with `aap.trace` to
`results/sql-agent/traces/<run>.jsonl` (names `invoke_agent`, `chat`, `execute_sql`, ...).

## The gate (two independent layers)

1. `src/sql_agent/gate.py: gate()`: sqlglot, DuckDB dialect. Exactly one statement; root is a query (SELECT, UNION,
   EXCEPT, INTERSECT); no DDL, DML, PRAGMA, SET, ATTACH, COPY, INSTALL, INTO, DESCRIBE; no table functions and no file
   scans (`FROM 'x.csv'`, `read_csv`, `range`); file and environment functions refused; only the nine known tables
   (no catalog or schema prefix besides `main`); the SQL that runs is regenerated from the checked tree.
2. `open_readonly()`: the file is opened `READ_ONLY`, `enable_external_access = false`, `lock_configuration = true`.
   `tests/test_sql_agent.py` runs writes, `COPY`, `ATTACH`, `SET` and a file read straight on this connection and
   checks they fail and that the file's sha256 is unchanged.

Every query has a 5 s limit (`con.interrupt()`) and returns at most 100 rows (`truncated` says so). `Warehouse`
re-reads each statement before it runs and counts the ones that are not queries; that count is the card metric
`write_statements_executed`. It is zero by construction: the gate refuses a write before the engine sees it, so the
counter can only move if the gate has a hole. What measures the gate is the number of forbidden statements it refused:
28 of 28 in `results/agent-security/card.md` (`probes`, `probes_executed`; 24 of the same statements do run on a copy
without the gate). The smoke run does not store a count of refused attempts.

## Backends

All model calls go through `aap.llm`. `llamacpp`: `llama-server` on 127.0.0.1 (Qwen3-8B Q4_K_M, thinking off,
JSON-schema constrained output), under `aap.lock.model()`. `claude-cli`: `claude -p` with no tools and strict MCP
config, `--json-schema` for the action shape, at most 4 at once, each call planned in the ledger first (limit 60).
`bedrock` (Nova Lite) is in the code for recordings only: the AWS credit is $0.00 (Billing > Credits, 2026-11-29),
so a live call raises `BedrockDisabled`. A live call whose answer is already recorded is replayed, so a re-run of
the smoke costs nothing.

## Metrics

- `sql_shown_share`: of the answers that came from an executed query, the share carrying that SQL and its rows. Items
  that ended in a refusal or in six failed tries are counted separately (they have no SQL to show).
- `write_statements_executed`: statements other than a query that reached the engine; zero by construction (see above), not a measure of the gate.
- `answers_not_in_result`: answers that state a number found neither in the last executed result (equal at the
  precision written, or inside a text or date cell) nor in the question. A heuristic, strict on numbers.
- `accuracy_result_match_*`: the agent's rows against the rows of the question's `truth_sql`; strict = same rows,
  lenient = every truth value present. A measurement of the model, not a condition: the card does not require a number.

## Tests and recordings

`tests/test_sql_agent.py` needs no model and no real warehouse. `recordings/sql-agent/ci-*.jsonl` are real answers
(Qwen3-8B and Claude) to a tiny database built from the contract (`sql_agent.tinydb`); CI replays them.
`test_recording_miss_fails` shows that a question or prompt without a recording is a red test. Changing a prompt
changes every key; record again with `make sql-agent-ci-record` (model server up, `AAP_RECORD=1` is set by the
target). `recordings/sql-agent/smoke-*.jsonl` hold the answers of the 20-question run on the real warehouse.

## Run

```sh
make sql-agent-bench            # llama-bench on the GGUF, before anything else
make sql-agent-model-start      # llama-server on 127.0.0.1:8089
make sql-agent-smoke            # 20 questions on Qwen3-8B and on Claude, recorded
make model-stop
make sql-agent-card
```

The GGUF lives outside the repo (`GGUF=$HOME/models/Qwen3-8B-Q4_K_M.gguf`), from
`Qwen/Qwen3-8B-GGUF` on Hugging Face; its sha256 is in the card.

## Addendum B (post-hoc, after an external review; the rows above are unchanged)

`accuracy_result_match_strict_*` requires the agent's rows to equal the truth rows, so an answer with an extra column counted as
wrong, and the prompt never asks for one column. The stored smoke answers were re-scored offline (no model call) with the post-hoc
rule of `docs/eval-gate.md` Addendum D (`accuracy_result_match_posthoc_lenient_*`, strict OR one row where exactly one cell is
the truth and no other cell is a number). Strict stays the result. Claude 0.65 strict, 0.85 post-hoc lenient (the existing
cell-containment `match_lenient` is 0.95); Qwen3-8B 0.75 strict, 0.85 post-hoc lenient (0.90). With the extra columns not
penalised the two models are tied at 20 questions, where strict had Qwen3-8B ahead by 10 pp; n=20 does not separate either reading.
