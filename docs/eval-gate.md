# eval-gate

Evaluation harness for the SQL agent: every phrasing of every intent is run through the `sql-agent` graph, the
agent's executed result is compared with the result of the intent's `truth_sql`, accuracy is reported with a 95%
interval and the run-to-run spread, a CI gate blocks a worse prompt, and an LLM judge is calibrated against the SQL
truth before anyone trusts it.

## Pre-registration (written before the first run, commit order is the proof)

Nothing below is changed after a result is seen. `git log -- docs/eval-gate.md results/eval-gate/threshold.json`
shows the order.

Models (no Bedrock call is made anywhere: the account has $0.00 of credit, decision 2026-11-29):

| Tag | Backend | Model | Role |
|---|---|---|---|
| `haiku` | `claude-cli` | `--model haiku` | cheap model, reference of the gate |
| `qwen3-8b` | `llamacpp` | Qwen3-8B Q4_K_M, temperature 0.5, seed = run number | local model, reported, not gated |
| `claude` | `claude-cli` | default alias `sonnet` | strong reference, reported, not gated |

Runs: `haiku` 3 reference runs (`haiku-ref-1..3`), `qwen3-8b` 3 runs, `claude` as many as the call budget leaves
(planned: 1 run on the first phrasing of each intent), one degraded-prompt run of `haiku` (`haiku-degraded-1`).
The ledger ceiling is 900 `claude -p` calls for the whole module; a call is planned in `results/eval-gate/budget.jsonl`
before it is made and the run stops on `BudgetExceeded`.

Scoring (per phrasing, by intent type, `src/eval_gate/compare.py`):
- `table`: the agent's result rows equal the truth rows as a multiset; order and column names are ignored.
- `number`: exactly one row and one column; equal to the truth within 0.005 absolute or 1e-6 relative.
- `string`: one row, one column, equal after trim and case folding.
- `bool`: one row, one column, a boolean equal to the truth.
- `set`: the set of first-column values equals the truth set.
- `UNANSWERABLE` intents: pass only when the agent declined (`{"sql": null}`), never because some query ran.
- No result because the SQL failed three times counts as wrong. The graph runs with `max_steps=3`.
- The final natural-language `answer` call of the graph is not made (it would double the calls and the score does not
  read it): the runner answers that node with a fixed stub. Every `write_sql` call is a real model call.

Statistics (`src/eval_gate/stats.py`): accuracy per run = correct phrasings / phrasings. Mean over the runs of a
model with a 95% percentile bootstrap interval resampling intents (10 000 resamples, seed 7; every resample draws
intents with replacement and recomputes every run's accuracy on them); min, max and standard deviation across runs;
accuracy per tag (pooled over runs).

Gate:
- Calibration runs: `haiku-ref-1` and `haiku-ref-2`. Candidate runs, recorded only after the threshold below is
  committed: `haiku-ref-3` (reference prompt, must pass) and `haiku-degraded-1` (must fail).
- `threshold = lower bound of the 95% interval of the calibration runs - MARGIN_PP`, `MARGIN_PP = 2.0` percentage points.
- A candidate passes when its accuracy is at or above the threshold. `make eval-gate-ci` replays the recordings of the
  candidate for the current prompt and exits 1 below the threshold, and also exits 1 on any missing recording (a changed
  prompt or graph changes the recording keys, so a prompt change needs a new recording by a real model).
- Degraded prompt (defined here, before any run): the schema block of the system prompt without table descriptions,
  column descriptions and metric definitions (names, types and tags stay). Everything else is identical.
- `gate_accepts_reference` is true when `haiku-ref-3` passes; `gate_rejects_degraded` is true when
  `haiku-degraded-1` fails. Neither is a condition on model quality: if the degraded prompt does not fall under the
  threshold, the card says false.

Judge (`src/eval_gate/judge.py`): the judge is `claude` (default alias), sees the question, the schema, the executed SQL
and the result rows (or the refusal), never the truth. Its label is `correct` or not. Labels for calibration come only
from the SQL truth comparison above. Intents are split before any judge run (seed 7): 20 dev, 46 test
(`results/eval-gate/judge-split.json`). Judged pool: the answers of `haiku-ref-1` and `haiku-degraded-1`.
Dev sample: 10 correct and 10 incorrect answers (dev intents), a parse check; nothing is tuned after it. Test sample:
up to 60 incorrect answers and as many correct ones from test intents, fixed seed. TPR and TNR on test with Wilson 95%
bounds. An unparsed verdict counts as "incorrect". `TNR_FLOOR = 0.60`: when the Wilson lower bound of TNR is below it,
`judge_can_gate` is false with rule `judge_tnr_below_floor`. The judge never replaces the SQL truth.

## Threshold (computed from the calibration runs only, committed before the candidate runs)

Calibration runs `haiku-ref-1` (accuracy 0.6688) and `haiku-ref-2` (0.6497), 157 phrasings each, 66 intents.
Mean 0.6592, 95% bootstrap interval [0.5570, 0.7548]. Threshold = 0.5570 - 0.02 = **0.5370**
(`results/eval-gate/threshold.json`). The candidates `haiku-ref-3` and `haiku-degraded-1` are recorded after this commit.

## Addendum A (written after the candidate run `haiku-degraded-1`, before any gated or judge run; threshold unchanged)

Result of the first degraded candidate (descriptions and metric definitions removed): accuracy 0.5669, which is
**above** the threshold 0.5370, so the gate did **not** reject it. This is reported on the card as
`gate_rejects_descriptions_only = false`. With 66 intents the interval is about 10 pp wide below the mean, so a
margin of 2 pp does not catch a loss of 8 pp. The threshold and margin are not touched.
A second degraded candidate is registered here and run once: `haiku-degraded-2`, schema block with table names only
(no columns, no descriptions, no metric definitions), first phrasing of each intent (66 items, the call budget does not
allow more). `gate_rejects_degraded` is computed on this candidate; both results are on the card, neither is dropped.

## Addendum B (before any judge run)

The 900-call ceiling is shared with the runs above, so the judge samples are smaller than registered: dev 8 correct and
8 incorrect answers, test up to 35 of each class (instead of 10 and 60). Everything else in the judge rules stands.
No Claude (sonnet) accuracy run is made: the budget goes to the judge first.

## Addendum C (before any `claude` run)

The card needs three models with at least 3 runs each. The ceiling leaves about 120 calls, so `claude` (default alias
`sonnet`) runs 3 times on a fixed subset: every third intent (22 of 66), first phrasing, 22 items per run. Its interval
resamples those 22 intents and is wide; the subset is stated on the card. It is reported, not gated.

## Addendum D (post-hoc, after an external review; the registered rules and results above are unchanged)

Named D because B and C are taken above; in the other module docs the same addendum is called "Addendum B (post-hoc, after an
external review)".

**What was.** The registered rule for `number` and `string` is "exactly one row and one column". The agent prompt never asks for
one column, so a correct answer with an extra column (`sku, name, price` for "which SKU is the most expensive") scored wrong.
A reviewer pointed this out. Checked: in `haiku-ref-1`, 31 of the 52 wrong phrasings are one row with several columns.

**What is.** A second, post-hoc result called `lenient`, shown next to strict on the cards (`*_lenient_*`, `*_posthoc_lenient_*`).
Strict is not replaced and stays the registered result; the gate in CI still uses the strict threshold. The lenient rule
(`compare.score(..., lenient=True)`, field `match_posthoc_lenient` in every run file): for `number` and `string`, one row with
several columns passes when exactly one cell equals the truth cell (same equality as strict) and, for a numeric truth, no other
cell of the row is a number (text such as SKU or a currency code, dates and `id` / `*_id` columns do not count). Everything
else (table, set, bool, UNANSWERABLE, two rows) is scored as in strict, so lenient is never below strict.

**Why this rule.** A row that lists several different numbers is not an answer to a question that asks for one, even when one
of them happens to equal the truth (`return_events 30, units_returned 42` for "how many return events"). Limits, all measured on
the stored runs (`make eval-gate-rescore-lenient`, offline):
- It is conservative: 19 phrasings across all runs contain the truth cell but still fail lenient because they list other
  numbers too (9 x `net_revenue_per_ad_dollar_paid_search`, 7 x `injected_product_returns`, 3 others).
- For a text truth it cannot tell a deliberate answer from a coincidence among several text cells; it only requires one match.
- It reads the stored rows (25 kept per item), so it is applied only where it can change a result (`number`, `string`).
- Chosen after seeing the failures, so it is post-hoc and not independent of the data. It was not tuned further after the
  numbers below were produced.

**Result (no model call, recomputed from `results/eval-gate/runs/*.json`).**

| | strict (registered) | lenient (post-hoc) |
|---|---|---|
| haiku, mean of 3 runs, 95% CI | 0.6561 [0.5541, 0.7516] | 0.8259 [0.7506, 0.8932] |
| haiku-ref-1 / ref-2 / ref-3 | 0.6688 / 0.6497 / 0.6497 | 0.8344 / 0.8153 / 0.8280 |
| qwen3-8b, mean of 3 runs | 0.6051 [0.4979, 0.7104] | 0.6964 [0.5987, 0.7901] |
| claude (sonnet, 22 items), mean of 3 | 0.6970 [0.5000, 0.8788] | 0.8333 [0.6818, 0.9697] |
| `anomaly` tag: haiku / qwen3-8b / claude | 0.0 / 0.0 / 0.0 | 0.7879 / 0.3939 / 1.0 |
| gate threshold | 0.5370 | 0.7284 (same rule on the lenient calibration runs) |
| `haiku-ref-3` (reference) / `haiku-degraded-2` / `haiku-degraded-1` | 0.6497 / 0.1667 / 0.5669 | 0.8280 / 0.1970 / 0.7325 |
| gate accepts reference / rejects table-names-only / rejects descriptions-only | true / true / false | true / true / false |
| judge TPR / TNR (test, n=70) | 0.9714 / 0.3143 (11 of 35) | 0.9600 / 0.5000 (10 of 20) |
| judge `can_gate` (Wilson lower bound of TNR vs 0.60) | false (0.1855) | false (0.2993) |

**Do the conclusions change?** No gate verdict flips. The gate still accepts the reference, rejects the table-names-only prompt
and still passes the prompt without descriptions (0.7325 against 0.7284). The `anomaly = 0.0` for every model was mostly this
scorer: it is 0.79 for Haiku and 1.0 for Sonnet lenient, and still 0.39 for Qwen3-8B. The judge reading changes in size, not in
direction: 14 of the 24 strict "false accepts" are answers that are correct under lenient, TNR rises from 0.31 to 0.50, and the
judge still cannot gate. The judge sample was drawn on strict labels, so under lenient the classes are 50 correct against 20
wrong, not balanced.

## Addendum E (post-hoc, after an external review; the registered rules, threshold and results above are unchanged)

Limit of the gate. The threshold (`src/eval_gate/gate.py:34`) is the lower bound of the 95% bootstrap interval of the
calibration runs minus 2 pp, and a candidate is compared with it as one unpaired run. The interval is about 10 pp wide
below the mean, so a drop of about 8 pp can pass: the prompt without descriptions (0.5669 against 0.5370) did. The gate
catches large regressions only. A paired comparison on the same items, which has more power, is used in
`docs/multi-agent-routing.md`; the eval gate does not use it, and its registered threshold is not changed here.
