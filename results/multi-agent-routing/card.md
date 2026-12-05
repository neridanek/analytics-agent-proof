# multi-agent-routing: result card

**Planner/SQL/checker graph against the single Sonnet agent on 66 intents: paired accuracy difference +0.015 (95% CI [-0.051, +0.076]), non-inferiority PASS at 10 pp, 61% of questions on Haiku, price-list cost 40% of the single agent.**

- Label: `real-claude-subscription`
- Ran at: 2026-11-29T23:00:47Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| paired_accuracy_diff_ci95 | 0.0152 | share points | runs/*.json | own-code | `real-claude-subscription` |
| paired_diff_ci95_low | -0.0505 | share points | runs/*.json | own-code | `real-claude-subscription` |
| paired_diff_ci95_high | 0.0758 | share points | runs/*.json | own-code | `real-claude-subscription` |
| noninferiority_verdict | PASS | PASS/FAIL | runs/*.json | own-code | `real-claude-subscription` |
| noninferiority_margin_pp | 10.0 | pp | docs/multi-agent-routing.md | own-code | `real-claude-subscription` |
| accuracy_ci95_single | 0.6869 | share | runs/*.json | own-code | `real-claude-subscription` |
| runs_single | 3 | runs | runs/*.json | own-code | `real-claude-subscription` |
| run_accuracy_min_single | 0.6818 | share | runs/*.json | own-code | `real-claude-subscription` |
| run_accuracy_max_single | 0.697 | share | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_ci95_graph | 0.702 | share | runs/*.json | own-code | `real-claude-subscription` |
| runs_graph | 3 | runs | runs/*.json | own-code | `real-claude-subscription` |
| run_accuracy_min_graph | 0.6667 | share | runs/*.json | own-code | `real-claude-subscription` |
| run_accuracy_max_graph | 0.7273 | share | runs/*.json | own-code | `real-claude-subscription` |
| paired_accuracy_diff_lenient_ci95 | -0.0354 | share points | runs/*.json | own-code | `real-claude-subscription` |
| paired_diff_lenient_ci95_low | -0.1061 | share points | runs/*.json | own-code | `real-claude-subscription` |
| paired_diff_lenient_ci95_high | 0.0253 | share points | runs/*.json | own-code | `real-claude-subscription` |
| noninferiority_verdict_lenient | FAIL | PASS/FAIL | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_lenient_ci95_single | 0.8889 | share | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_lenient_ci95_graph | 0.8535 | share | runs/*.json | own-code | `real-claude-subscription` |
| routed_to_cheap_share | 0.6111 | share | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_graph_cheap_routed | 0.7686 | share | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_single_on_cheap_routed | 0.6942 | share | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_graph_strong_routed | 0.5974 | share | runs/*.json | own-code | `real-claude-subscription` |
| accuracy_single_on_strong_routed | 0.6753 | share | runs/*.json | own-code | `real-claude-subscription` |
| routed_to_cheap_share_tag_simple | 0.8933 | share | runs/*.json | own-code | `real-claude-subscription` |
| routed_to_cheap_share_tag_other | 0.439 | share | runs/*.json | own-code | `real-claude-subscription` |
| sendback_share | 0.0152 | share | runs/*.json | own-code | `real-claude-subscription` |
| usd_per_question_routed | 0.005238 | usd (price-list) | runs/graph-*.json, prices.toml | own-code | `real-claude-subscription` |
| usd_per_question_single | 0.013003 | usd (price-list) | runs/single-*.json, prices.toml | own-code | `real-claude-subscription` |
| usd_cost_ratio_routed_to_single | 0.4028 | ratio | runs/*.json, prices.toml | own-code | `real-claude-subscription` |
| tokens_per_question_routed | 5521.6 | tokens | runs/graph-*.json | own-code | `real-claude-subscription` |
| tokens_per_question_single | 5411.8 | tokens | runs/single-*.json | own-code | `real-claude-subscription` |
| model_calls_per_question_routed | 2.02 | calls | runs/graph-*.json | own-code | `real-claude-subscription` |
| model_calls_per_question_single | 1.0 | calls | runs/single-*.json | own-code | `real-claude-subscription` |
| graph_pays_off | true | bool | runs/*.json | own-code | `real-claude-subscription` |
| claude_cli_calls_used | 620 | calls | budget.jsonl | own-code | `real-claude-subscription` |
| bedrock_calls | 0 | calls | docs/multi-agent-routing.md | own-code | `real-claude-subscription` |

Notes:

- `paired_accuracy_diff_ci95`: graph minus single (Sonnet), mean over 3 paired run(s) and 66 intents; 95% percentile bootstrap [-0.0505, 0.0758] resampling intents (10000 resamples, seed 7); item pairs {'both_correct': 127, 'only_graph': 12, 'only_single': 9, 'both_wrong': 50}
- `noninferiority_verdict`: PASS when the lower bound -0.0505 is above -0.1; margin pre-registered in docs/multi-agent-routing.md before the first run
- `accuracy_ci95_single`: mean accuracy over 3 run(s), 95% percentile bootstrap [0.5758, 0.7929] resampling 66 intents; 66 items per run (first phrasing of each intent)
- `accuracy_ci95_graph`: mean accuracy over 3 run(s), 95% percentile bootstrap [0.5909, 0.8030] resampling 66 intents; 66 items per run (first phrasing of each intent)
- `paired_accuracy_diff_lenient_ci95`: POST-HOC lenient scorer (docs/multi-agent-routing.md Addendum B), not the registered rule: graph minus single, mean over 3 paired run(s) and 66 intents; 95% percentile bootstrap [-0.1061, 0.0253] (10000 resamples, seed 7); item pairs {'both_correct': 162, 'only_graph': 7, 'only_single': 14, 'both_wrong': 15}
- `noninferiority_verdict_lenient`: POST-HOC lenient scorer (docs/multi-agent-routing.md Addendum B), not the registered rule: PASS when the lower bound -0.1061 is above -0.1; the registered verdict above is the strict one
- `accuracy_lenient_ci95_single`: POST-HOC lenient scorer (docs/multi-agent-routing.md Addendum B), not the registered rule: mean accuracy over 3 run(s), 95% percentile bootstrap [0.8131, 0.9545] resampling 66 intents
- `accuracy_lenient_ci95_graph`: POST-HOC lenient scorer (docs/multi-agent-routing.md Addendum B), not the registered rule: mean accuracy over 3 run(s), 95% percentile bootstrap [0.7677, 0.9293] resampling 66 intents
- `routed_to_cheap_share`: share of questions the planner routed to Haiku, mean over 3 graph run(s)
- `accuracy_graph_cheap_routed`: graph arm, questions routed to Haiku (n=121 item-runs)
- `accuracy_single_on_cheap_routed`: single arm (Sonnet) on the same items the graph routed to Haiku, same run number
- `accuracy_graph_strong_routed`: graph arm, questions routed to Sonnet (n=77 item-runs)
- `accuracy_single_on_strong_routed`: single arm on the items the graph routed to Sonnet
- `routed_to_cheap_share_tag_simple`: planner labels against the question set's own tags (descriptive, never used for routing); n=75
- `routed_to_cheap_share_tag_other`: planner labels against the question set's own tags (descriptive, never used for routing); n=123
- `sendback_share`: share of graph questions the checker sent back to Sonnet
- `usd_per_question_routed`: label price-list: list-price equivalent of measured tokens, NOT billed (subscription); Anthropic price page https://platform.claude.com/docs/en/about-claude/pricing read 2026-11-29T22:58:00Z: Haiku 5.5 $0.1/$0.5, Sonnet 5.5 $2.0/$10.0 per MTok in/out; all input tokens at the base rate (upper bound)
- `usd_per_question_single`: label price-list: list-price equivalent of measured tokens, NOT billed (subscription); Anthropic price page https://platform.claude.com/docs/en/about-claude/pricing read 2026-11-29T22:58:00Z: Haiku 5.5 $0.1/$0.5, Sonnet 5.5 $2.0/$10.0 per MTok in/out; all input tokens at the base rate (upper bound)
- `usd_cost_ratio_routed_to_single`: price-list equivalent of the graph divided by that of the single agent
- `tokens_per_question_routed`: input plus output tokens of every model call of the graph (planner, SQL, send-back) per question
- `graph_pays_off`: true only when the verdict is PASS and the price-list cost per question is below the single agent's; verdict PASS, cost ratio 0.403
- `claude_cli_calls_used`: ledger result lines; ceiling 900 for the module
- `bedrock_calls`: AWS credit $0.00 (2026-11-29): no Bedrock call in this module

## Models

| Backend | Model | Version | Parameters |
|---|---|---|---|
| claude-cli | haiku | alias resolved to claude-haiku-5-5 on 2026-11-29T22:58:38Z; 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |
| claude-cli | sonnet | alias resolved to claude-sonnet-5-5 on 2026-11-29T22:58:38Z; 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |

## Inputs

```json
{
  "arms": "single: sql-agent graph on Sonnet, full schema; graph: planner (Haiku) / sql (Haiku or Sonnet) / checker (deterministic)",
  "bedrock": "not run: AWS credit $0.00",
  "bootstrap": {
    "resamples": 10000,
    "seed": 7
  },
  "kept": "nothing: no local model, no container",
  "margin_pp": 10.0,
  "max_steps": 3,
  "questions": "evals/questions.yml: 66 intents, first phrasing of each, same items in both arms",
  "retrieval": "catalog-retrieval, committed vectors, K_TABLES 5, K_METRICS 2",
  "routing_rule": "planner difficulty simple -> Haiku, anything else -> Sonnet; checker send-back once, on Sonnet",
  "runs": "3 paired runs (single-N and graph-N)"
}
```

## Replicate

Seed: 7.

```sh
make warehouse-data-build
make multi-agent-routing-resolve
make multi-agent-routing-run
make multi-agent-routing-card
```

## Preview or Beta features touched

none
