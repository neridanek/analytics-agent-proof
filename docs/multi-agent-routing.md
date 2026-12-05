# multi-agent-routing

A planner, a SQL agent and a checker as separate LangGraph nodes, where the planner sends simple questions to a cheaper
model. The module asks one question: does this graph earn its place against the single agent on the same items, in
accuracy (non-inferiority) and in cost? If it does not, the card says so.

## Pre-registration (written and committed before the first real run, commit order is the proof)

Nothing below is changed after a result is seen; later changes are addenda at the end of this file, dated, with the reason.
`git log -- docs/multi-agent-routing.md` shows the order. No Bedrock call is made anywhere (AWS credit $0.00, decision
2026-11-29), and no local model, no Docker.

### Models

| Tag | Backend | Alias | Role |
|---|---|---|---|
| `haiku` | `claude-cli` | `--model haiku` | cheap model: the planner call and the SQL of questions routed `cheap` |
| `sonnet` | `claude-cli` | default alias `sonnet` | strong model: the single agent, the SQL of questions routed `strong`, every send-back |

Both go through the Claude Code subscription (`claude -p`), so no USD is billed. The model ids the aliases resolve to are in
`results/multi-agent-routing/models.json` (read on the run date).

### Arms

- **single**: the `sql-agent` graph (`schema -> write_sql -> execute -> answer`) on Sonnet with the full schema and every
  metric definition in the prompt. This is the eval-gate `claude` configuration: `max_steps=3`, final answer node stubbed.
- **graph**: three nodes.
  1. `planner`: catalog-retrieval picks the tables and metrics (committed vectors, no model call, K_TABLES=5, K_METRICS=2,
     METRIC_MIN_SCORE=0.60 as in `docs/catalog-retrieval.md`); one Haiku call returns `difficulty` (`simple` or `hard`) and a
     one-or-two sentence plan (`src/multi_agent_routing/prompts.py`).
  2. `sql`: writes one SELECT and runs it through the `sql-agent` read-only gate, up to 3 tries, a gate error goes back as
     text. The prompt holds only the retrieved tables and metrics plus the plan.
  3. `checker`: deterministic, no model call (`src/multi_agent_routing/checker.py`).

### Routing rule

The planner's `difficulty` decides. `simple` routes the SQL to Haiku (`cheap`); `hard`, a missing field, an unparsed reply or
any other value routes it to Sonnet (`strong`). "Simple" is defined in the planner prompt: one SELECT over at most two tables,
no listed metric, no currency conversion, no window function, no comparison of two periods, answerable from the tables;
when unsure the planner says `hard`. The `tags` of `evals/questions.yml` are never given to the planner and never used for
routing; the card reports how the planner's labels line up with them.

### Checker and send-back

Findings: an empty result; a result cut by the row cap; a column named like a fraction metric of `semantics/metrics.yml`
outside its range (`return_rate` in [0, 1], `gross_margin_pct` in [-1, 1], any other fraction metric or any column named
`*pct`, `*percent`, `*rate`, `*share`, `*ratio`, `*attainment` outside [-1, 10]: a percentage written as 40 instead of 0.4);
a single text or date key column with a repeated value (the grain is finer than the key). A refusal (`{"sql": null}`) is not
checked. On a finding the question goes back to the `sql` node **once**, always on Sonnet, with the findings as text; if the
second try gives no executable SQL, the first result is kept. After the second pass the result stands, findings or not.

### Items, runs and the call plan

- Items: the first phrasing of each of the 66 intents (66 items, `evals/questions.yml`), the same items in both arms.
  157 phrasings x 3 runs x 2 arms x several model calls does not fit the 900-call ceiling of `claude-cli`; the subset is
  chosen here, before any result, as "first phrasing of every intent" (the unit of resampling stays the intent).
- Runs: 3 pairs, `single-1..3` and `graph-1..3`; in run N both arms answer the same 66 items. A run has its own recording
  file, so a repeat is a fresh draw of the model, not a replay.
- Calls (estimate from eval-gate, where a Haiku or Sonnet item took 1.0 SQL call): single about 66 x 1.0, graph about 66 x
  (1 planner + 1.0 SQL + 0.1 send-back); per pair about 205, three pairs about 620, plus about 10 for smoke and the model-id
  check. Plan: at most about 650 of the 900; the ledger (`Ledger.plan` before every call, append-only
  `results/multi-agent-routing/budget.jsonl`) is the hard stop. If `BudgetExceeded` ends a run, that run is not written, the
  card counts only complete pairs and says how many there were.

### Scoring and statistics

Scoring is the eval-gate scorer (`eval_gate.compare.score`: result sets against `truth_sql` by type, `UNANSWERABLE` passes
only on a refusal). Accuracy per arm: mean over its runs, 95% percentile bootstrap resampling intents (10 000 resamples,
seed 7, `eval_gate.stats.bootstrap`).

`paired_accuracy_diff_ci95` = graph minus single. Per intent: the mean over runs of (graph correct - single correct); mean
over intents with a 95% percentile bootstrap resampling intents (10 000 resamples, seed 7).

### Non-inferiority

**Margin: 10 percentage points** (`stats.MARGIN = 0.10`). `noninferiority_verdict` is `PASS` when the lower bound of the 95%
interval of `paired_accuracy_diff_ci95` is above -0.10, otherwise `FAIL`. A wide interval that crosses -0.10 is `FAIL`, not
"inconclusive": with 66 intents the interval is about 10 pp wide below the mean, which is why the margin is not 2 or 5 pp.
The margin is a choice, not a measurement: it is larger than the Haiku-to-Sonnet gap eval-gate measured (0.656 against
0.697, different items) and equal to the interval's own width. The graph "pays off" only when the verdict is `PASS` **and**
`usd_per_question_routed` is below the single agent's.

### Cost and tokens

- `routed_to_cheap_share`: mean over the graph runs of the share of items routed `cheap`.
- `tokens_per_question_routed`: input plus output tokens of every model call of the graph (planner, SQL, send-back) per
  item, mean over runs; the single agent's value is reported next to it. Input tokens are as the CLI reports them (cache
  reads and writes included).
- `usd_per_question_routed`: no real USD is billed (subscription). The value is the **price-list equivalent**: measured
  tokens per model tag times the Anthropic list price read on 2026-11-29 from
  https://platform.claude.com/docs/en/about-claude/pricing (`src/multi_agent_routing/prices.toml`: Haiku 5.5 $0.10 / $0.50
  and Sonnet 5.5 $2.00 / $10.00 per million input / output tokens, prompts up to 100 000 tokens). All input tokens are priced
  at the base input rate, so both arms are upper bounds. The metric note carries label `price-list`.

## Addendum A (2026-11-29, after the smoke run, before any measured run)

The smoke run (`smoke-single`, `smoke-graph`: 4 items, every 17th intent, 8 graph calls and 4 single calls, ledgered)
showed a planner that labelled all 4 questions `hard`, among them "How many customers do we have?": the first planner prompt
said "when unsure, answer hard" and the candidate metrics it was shown (`active_customers` for a customer count) pulled it
to `hard`, and its plans asked for confirmation. That prompt would have routed nothing to Haiku, so the planner prompt is
rewritten once: the hints are declared hints, the planner must judge the question and not ask for confirmation, "when
unsure, hard" is removed, and the plan is capped at two sentences. This supersedes the sentence "when unsure the planner says
`hard`" in the routing rule above; everything else (rule, margin, items, runs, checker, statistics) stands. The smoke
answers of the old prompt stay in `recordings/multi-agent-routing/smoke-graph.jsonl`. The prompt is not changed again.

## Results (written after the runs; numbers from `results/multi-agent-routing/card.json`, runs in `runs/`)

3 paired runs, 66 items each, 620 `claude -p` calls in the ledger (smoke and model-id check included, ceiling 900), zero
Bedrock calls.

- Accuracy: single (Sonnet) 0.687, 95% CI [0.576, 0.793]; graph 0.702, [0.591, 0.803]. Per run: single 0.697 / 0.682 / 0.682,
  graph 0.712 / 0.727 / 0.667.
- `paired_accuracy_diff_ci95` = +0.015, 95% CI [-0.051, +0.076]. The lower bound is above -0.10, so `noninferiority_verdict`
  is **PASS**. The interval also contains 0: the data show no loss beyond 10 pp, they do not show a gain.
- `routed_to_cheap_share` = 0.611 (121 of 198 item-runs). Routed to Haiku the graph scored 0.769 against 0.694 for Sonnet on the
  same items; routed to Sonnet it scored 0.597 against 0.675 for the single agent on those items. The planner sends the
  easier questions to Haiku, so the first number is not "Haiku beats Sonnet"; the second shows that on the hard share the
  graph (retrieved tables, plan from Haiku) did not do better than the single agent. Both comparisons are descriptive, with
  no interval, on 121 and 77 item-runs.
- Cost per question, price-list equivalent (not billed): graph $0.0052, single $0.0130, a ratio of 0.40. Tokens per question: graph
  5 522, single 5 412 (about the same, so the saving is the price per token of Haiku, 20x lower than Sonnet, not fewer tokens);
  model calls per question 2.02 against 1.00. The checker sent 1.5% of the questions back.
- Planner against the set's own tags: 89% of the `simple`-tagged questions were routed cheap, 44% of the others.
- `graph_pays_off`: true (PASS and a lower price-list cost). Limits: 66 intents, one phrasing each; the graph differs from the
  single agent in three things at once (retrieval, plan, routing), so the card does not split the gain among them; the cost is
  a list-price equivalent of subscription tokens with every input token at the base rate; the 10 pp margin is wide.

Margin sensitivity: the lower bound -0.0505 clears the registered 10 pp margin but would miss a 5 pp margin by 0.0005, so
under a 5 pp margin this graph would also read FAIL. The cost ratio is 0.40 of the single agent either way. The 10 pp margin
was registered before the runs; it is wide, and a buyer with a tighter tolerance should read the interval, not the verdict.

## Addendum B (post-hoc, after an external review; the registered verdict above is unchanged)

**What was.** The graph and the single agent were scored with the eval-gate scorer, which for `number` and `string` requires
exactly one row and one column. The agents are never asked for one column, so correct answers with an extra column scored wrong
(see `docs/eval-gate.md` Addendum D for the rule and its limits). The margin of 10 pp was registered for that strict score.

**What is.** The same runs re-scored offline with the post-hoc lenient reading (`match_posthoc_lenient`, no model call), next to
strict on the card (`*_lenient_*`). Strict stays the registered result.

| | strict (registered) | lenient (post-hoc) |
|---|---|---|
| single (Sonnet) accuracy, 3 runs, 95% CI | 0.6869 | 0.8889 [0.8131, 0.9545] |
| graph accuracy, 3 runs, 95% CI | 0.7020 | 0.8535 [0.7677, 0.9293] |
| paired difference graph minus single, 95% CI | +0.0152 [-0.0505, +0.0758] | -0.0354 [-0.1061, +0.0253] |
| item pairs (both correct / only graph / only single / both wrong) | 127 / 12 / 9 / 50 | 162 / 7 / 14 / 15 |
| non-inferiority at 10 pp | PASS | FAIL (lower bound -0.1061 against -0.10) |

**Does the conclusion change?** Yes, on the post-hoc reading. The lower bound moves from -0.0505 to -0.1061, 0.6 pp past the
margin. Counted over the stored items, the single arm gains 40 phrasing-runs from the lenient rule and the graph 30. The card does
not explain why; this addendum does not either. Neither verdict is "the" verdict: the registered one is PASS, the post-hoc one is
FAIL by 0.6 pp, and with 66 intents the interval is wide enough that the honest reading is "the non-inferiority is not
established at 10 pp once extra columns are not penalised". `graph_pays_off` (true) is a strict-based row and is not recomputed.
