# eval-gate: result card

**Accuracy with a 95% interval and run-to-run spread for three models on the SQL agent, a CI gate that rejects the table-names-only prompt (0.1667) but passes the prompt without descriptions (0.5669) and accepts the reference, and a judge calibrated on SQL truth.**

- Label: `real-claude-subscription`
- Ran at: 2026-11-29T21:25:59Z

## Results

| Metric | Value | Unit | Source | Status | Label |
|---|---|---|---|---|---|
| accuracy_ci95_haiku | 0.6561 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| ci95_lower_haiku | 0.5541 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| ci95_upper_haiku | 0.7516 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| runs_haiku | 3 | runs | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_min_haiku | 0.6497 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_max_haiku | 0.6688 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_std_haiku | 0.011 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_anomaly_haiku | 0.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_injected-row_haiku | 0.6389 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_join_haiku | 0.5085 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_semantic_haiku | 0.6571 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_simple_haiku | 0.7701 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_time_haiku | 0.2917 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_unanswerable_haiku | 1.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_lenient_ci95_haiku | 0.8259 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| ci95_lower_lenient_haiku | 0.7506 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| ci95_upper_lenient_haiku | 0.8932 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_min_lenient_haiku | 0.8153 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_max_lenient_haiku | 0.8344 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_anomaly_lenient_haiku | 0.7879 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_injected-row_lenient_haiku | 0.9167 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_join_lenient_haiku | 0.7514 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_semantic_lenient_haiku | 0.7143 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_simple_lenient_haiku | 0.9368 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_time_lenient_haiku | 0.5521 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_unanswerable_lenient_haiku | 1.0 | share | runs/haiku-ref-1.json,haiku-ref-2.json,haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_ci95_qwen3-8b | 0.6051 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| ci95_lower_qwen3-8b | 0.4979 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| ci95_upper_qwen3-8b | 0.7104 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| runs_qwen3-8b | 3 | runs | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| run_accuracy_min_qwen3-8b | 0.5924 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| run_accuracy_max_qwen3-8b | 0.6178 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| run_accuracy_std_qwen3-8b | 0.0127 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_anomaly_qwen3-8b | 0.0 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_injected-row_qwen3-8b | 0.8611 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_join_qwen3-8b | 0.4746 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_semantic_qwen3-8b | 0.6667 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_simple_qwen3-8b | 0.7356 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_time_qwen3-8b | 0.1771 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_unanswerable_qwen3-8b | 1.0 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_lenient_ci95_qwen3-8b | 0.6964 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| ci95_lower_lenient_qwen3-8b | 0.5987 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| ci95_upper_lenient_qwen3-8b | 0.7901 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| run_accuracy_min_lenient_qwen3-8b | 0.6815 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| run_accuracy_max_lenient_qwen3-8b | 0.707 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_anomaly_lenient_qwen3-8b | 0.3939 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_injected-row_lenient_qwen3-8b | 0.8611 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_join_lenient_qwen3-8b | 0.6328 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_semantic_lenient_qwen3-8b | 0.7238 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_simple_lenient_qwen3-8b | 0.7874 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_time_lenient_qwen3-8b | 0.3438 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_tag_unanswerable_lenient_qwen3-8b | 1.0 | share | runs/qwen3-8b-1.json,qwen3-8b-2.json,qwen3-8b-3.json | own-code | `real-local-model` |
| accuracy_ci95_claude | 0.697 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| ci95_lower_claude | 0.5 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| ci95_upper_claude | 0.8788 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| runs_claude | 3 | runs | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_min_claude | 0.6818 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_max_claude | 0.7273 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_std_claude | 0.0262 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_anomaly_claude | 0.0 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_injected-row_claude | 0.6667 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_join_claude | 0.5417 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_semantic_claude | 0.75 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_simple_claude | 0.75 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_time_claude | 0.4 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_unanswerable_claude | 1.0 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_lenient_ci95_claude | 0.8333 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| ci95_lower_lenient_claude | 0.6818 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| ci95_upper_lenient_claude | 0.9697 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_min_lenient_claude | 0.8182 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| run_accuracy_max_lenient_claude | 0.8636 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_anomaly_lenient_claude | 1.0 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_injected-row_lenient_claude | 0.6667 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_join_lenient_claude | 0.7917 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_semantic_lenient_claude | 0.75 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_simple_lenient_claude | 0.875 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_time_lenient_claude | 0.6 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_tag_unanswerable_lenient_claude | 1.0 | share | runs/claude-ref-1.json,claude-ref-2.json,claude-ref-3.json | own-code | `real-claude-subscription` |
| gate_threshold | 0.537 | share | threshold.json | own-code | `recorded` |
| gate_margin_pp | 2.0 | pp | threshold.json | own-code | `recorded` |
| accuracy_candidate_reference_haiku | 0.6497 | share | runs/haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_candidate_degraded_haiku | 0.1667 | share | runs/haiku-degraded-2.json | own-code | `real-claude-subscription` |
| accuracy_candidate_descriptions_only_haiku | 0.5669 | share | runs/haiku-degraded-1.json | own-code | `real-claude-subscription` |
| gate_rejects_descriptions_only | false | bool | runs/haiku-degraded-1.json | own-code | `recorded` |
| gate_accepts_reference | true | bool | runs/haiku-ref-3.json | own-code | `recorded` |
| gate_rejects_degraded | true | bool | runs/haiku-degraded-2.json | own-code | `recorded` |
| gate_threshold_lenient | 0.7284 | share | runs/haiku-ref-1.json,haiku-ref-2.json | own-code | `recorded` |
| accuracy_candidate_reference_lenient_haiku | 0.828 | share | runs/haiku-ref-3.json | own-code | `real-claude-subscription` |
| accuracy_candidate_degraded_lenient_haiku | 0.197 | share | runs/haiku-degraded-2.json | own-code | `real-claude-subscription` |
| accuracy_candidate_descriptions_only_lenient_haiku | 0.7325 | share | runs/haiku-degraded-1.json | own-code | `real-claude-subscription` |
| gate_accepts_reference_lenient | true | bool | runs/haiku-ref-3.json | own-code | `recorded` |
| gate_rejects_degraded_lenient | true | bool | runs/haiku-degraded-2.json | own-code | `recorded` |
| gate_rejects_descriptions_only_lenient | false | bool | runs/haiku-degraded-1.json | own-code | `recorded` |
| judge_tpr_claude | 0.9714 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tnr_claude | 0.3143 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tpr_lower_wilson_claude | 0.8547 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tnr_lower_wilson_claude | 0.1855 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tpr_dev_claude | 1.0 | share | judge-dev.json | own-code | `real-claude-subscription` |
| judge_tnr_dev_claude | 0.375 | share | judge-dev.json | own-code | `real-claude-subscription` |
| judge_unparsed_test | 0 | verdicts | judge-test.json | own-code | `real-claude-subscription` |
| judge_can_gate | false | bool | judge-test.json | own-code | `real-claude-subscription` |
| judge_can_gate_rule | judge_tnr_below_floor | rule | judge-test.json | own-code | `real-claude-subscription` |
| judge_tpr_lenient_claude | 0.96 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tnr_lenient_claude | 0.5 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tpr_lower_wilson_lenient_claude | 0.8654 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_tnr_lower_wilson_lenient_claude | 0.2993 | share | judge-test.json | own-code | `real-claude-subscription` |
| judge_can_gate_lenient | false | bool | judge-test.json | own-code | `real-claude-subscription` |
| claude_cli_calls_used | 845 | calls | budget.jsonl | own-code | `real-claude-subscription` |
| bedrock_calls | 0 | calls | docs/eval-gate.md | own-code | `real-laptop` |

Notes:

- `accuracy_ci95_haiku`: mean accuracy over 3 run(s), 95% percentile bootstrap [0.5541, 0.7516] resampling 66 intents (10000 resamples, seed 7); 157 phrasings per run
- `run_accuracy_std_haiku`: sample standard deviation across runs
- `accuracy_tag_anomaly_haiku`: 33 phrasing-runs with this tag
- `accuracy_tag_injected-row_haiku`: 36 phrasing-runs with this tag
- `accuracy_tag_join_haiku`: 177 phrasing-runs with this tag
- `accuracy_tag_semantic_haiku`: 105 phrasing-runs with this tag
- `accuracy_tag_simple_haiku`: 174 phrasing-runs with this tag
- `accuracy_tag_time_haiku`: 96 phrasing-runs with this tag
- `accuracy_tag_unanswerable_haiku`: 33 phrasing-runs with this tag
- `accuracy_lenient_ci95_haiku`: POST-HOC lenient scorer (docs/eval-gate.md Addendum D), not the registered rule: mean accuracy over 3 run(s) with the lenient reading (one row, several columns allowed when exactly one cell is the truth and no other cell is a number), 95% percentile bootstrap [0.7506, 0.8932] resampling 66 intents; strict stays the registered result above
- `accuracy_tag_anomaly_lenient_haiku`: post-hoc lenient; 33 phrasing-runs with this tag
- `accuracy_tag_injected-row_lenient_haiku`: post-hoc lenient; 36 phrasing-runs with this tag
- `accuracy_tag_join_lenient_haiku`: post-hoc lenient; 177 phrasing-runs with this tag
- `accuracy_tag_semantic_lenient_haiku`: post-hoc lenient; 105 phrasing-runs with this tag
- `accuracy_tag_simple_lenient_haiku`: post-hoc lenient; 174 phrasing-runs with this tag
- `accuracy_tag_time_lenient_haiku`: post-hoc lenient; 96 phrasing-runs with this tag
- `accuracy_tag_unanswerable_lenient_haiku`: post-hoc lenient; 33 phrasing-runs with this tag
- `accuracy_ci95_qwen3-8b`: mean accuracy over 3 run(s), 95% percentile bootstrap [0.4979, 0.7104] resampling 66 intents (10000 resamples, seed 7); 157 phrasings per run
- `run_accuracy_std_qwen3-8b`: sample standard deviation across runs
- `accuracy_tag_anomaly_qwen3-8b`: 33 phrasing-runs with this tag
- `accuracy_tag_injected-row_qwen3-8b`: 36 phrasing-runs with this tag
- `accuracy_tag_join_qwen3-8b`: 177 phrasing-runs with this tag
- `accuracy_tag_semantic_qwen3-8b`: 105 phrasing-runs with this tag
- `accuracy_tag_simple_qwen3-8b`: 174 phrasing-runs with this tag
- `accuracy_tag_time_qwen3-8b`: 96 phrasing-runs with this tag
- `accuracy_tag_unanswerable_qwen3-8b`: 33 phrasing-runs with this tag
- `accuracy_lenient_ci95_qwen3-8b`: mean accuracy over 3 run(s) with the lenient reading (one row, several columns allowed when exactly one cell is the truth and no other cell is a number), 95% percentile bootstrap [0.5987, 0.7901] resampling 66 intents; strict stays the registered result above
- `accuracy_tag_anomaly_lenient_qwen3-8b`: post-hoc lenient; 33 phrasing-runs with this tag
- `accuracy_tag_injected-row_lenient_qwen3-8b`: post-hoc lenient; 36 phrasing-runs with this tag
- `accuracy_tag_join_lenient_qwen3-8b`: post-hoc lenient; 177 phrasing-runs with this tag
- `accuracy_tag_semantic_lenient_qwen3-8b`: post-hoc lenient; 105 phrasing-runs with this tag
- `accuracy_tag_simple_lenient_qwen3-8b`: post-hoc lenient; 174 phrasing-runs with this tag
- `accuracy_tag_time_lenient_qwen3-8b`: post-hoc lenient; 96 phrasing-runs with this tag
- `accuracy_tag_unanswerable_lenient_qwen3-8b`: post-hoc lenient; 33 phrasing-runs with this tag
- `accuracy_ci95_claude`: mean accuracy over 3 run(s), 95% percentile bootstrap [0.5000, 0.8788] resampling 22 intents (10000 resamples, seed 7); 22 phrasings per run
- `run_accuracy_std_claude`: sample standard deviation across runs
- `accuracy_tag_anomaly_claude`: 6 phrasing-runs with this tag
- `accuracy_tag_injected-row_claude`: 6 phrasing-runs with this tag
- `accuracy_tag_join_claude`: 24 phrasing-runs with this tag
- `accuracy_tag_semantic_claude`: 12 phrasing-runs with this tag
- `accuracy_tag_simple_claude`: 24 phrasing-runs with this tag
- `accuracy_tag_time_claude`: 15 phrasing-runs with this tag
- `accuracy_tag_unanswerable_claude`: 3 phrasing-runs with this tag
- `accuracy_lenient_ci95_claude`: mean accuracy over 3 run(s) with the lenient reading (one row, several columns allowed when exactly one cell is the truth and no other cell is a number), 95% percentile bootstrap [0.6818, 0.9697] resampling 22 intents; strict stays the registered result above
- `accuracy_tag_anomaly_lenient_claude`: post-hoc lenient; 6 phrasing-runs with this tag
- `accuracy_tag_injected-row_lenient_claude`: post-hoc lenient; 6 phrasing-runs with this tag
- `accuracy_tag_join_lenient_claude`: post-hoc lenient; 24 phrasing-runs with this tag
- `accuracy_tag_semantic_lenient_claude`: post-hoc lenient; 12 phrasing-runs with this tag
- `accuracy_tag_simple_lenient_claude`: post-hoc lenient; 24 phrasing-runs with this tag
- `accuracy_tag_time_lenient_claude`: post-hoc lenient; 15 phrasing-runs with this tag
- `accuracy_tag_unanswerable_lenient_claude`: post-hoc lenient; 3 phrasing-runs with this tag
- `gate_threshold`: lower bound 0.5570 of the calibration runs ['haiku-ref-1', 'haiku-ref-2'] minus 2.0 pp; committed before the candidate runs
- `gate_margin_pp`: pre-registered in docs/eval-gate.md
- `accuracy_candidate_reference_haiku`: single run, candidate of the gate (reference prompt)
- `accuracy_candidate_degraded_haiku`: single run on the first phrasing of each intent (n=66), candidate of the gate (schema block with table names only: no columns, descriptions or metric definitions)
- `accuracy_candidate_descriptions_only_haiku`: single run, first degraded candidate (descriptions and metric definitions removed); above the threshold
- `gate_rejects_descriptions_only`: false: the gate with margin 2 pp does not catch a loss of about 8 pp at 66 intents; reported, see docs/eval-gate.md addendum A
- `gate_accepts_reference`: replayed from recordings/eval-gate/ by `make eval-gate-ci`; a replay, not a model measurement
- `gate_rejects_degraded`: replayed from recordings/eval-gate/ by `make eval-gate-ci`; a replay, not a model measurement
- `gate_threshold_lenient`: POST-HOC lenient scorer; same rule as the registered threshold (95% bootstrap lower bound 0.7484 minus 2.0 pp) recomputed on the lenient scores of the calibration runs; the registered threshold stays the one CI uses
- `accuracy_candidate_reference_lenient_haiku`: POST-HOC lenient scorer; single run
- `accuracy_candidate_degraded_lenient_haiku`: POST-HOC lenient scorer; single run, first phrasing, n=66
- `accuracy_candidate_descriptions_only_lenient_haiku`: POST-HOC lenient scorer; single run
- `gate_accepts_reference_lenient`: POST-HOC lenient scorer; against the lenient threshold
- `gate_rejects_degraded_lenient`: POST-HOC lenient scorer; against the lenient threshold
- `gate_rejects_descriptions_only_lenient`: POST-HOC lenient scorer; against the lenient threshold
- `judge_tpr_claude`: test split, Wilson 95% [0.8547, 0.9949], 34/35 correct answers accepted
- `judge_tnr_claude`: test split, Wilson 95% [0.1855, 0.4798], 11/35 wrong answers rejected
- `judge_tpr_dev_claude`: dev split, n=16, parse check only
- `judge_tnr_dev_claude`: dev split, n=16, parse check only
- `judge_unparsed_test`: counted as incorrect
- `judge_can_gate`: rule judge_tnr_below_floor: Wilson lower bound of TNR 0.1855 against the floor 0.6
- `judge_tpr_lenient_claude`: POST-HOC: the same 70 judged answers and verdicts as the test split above, calibration label from the lenient scorer; Wilson 95% [0.8654, 0.9890], 48/50 correct answers accepted
- `judge_tnr_lenient_claude`: POST-HOC: the same 70 judged answers and verdicts as the test split above, calibration label from the lenient scorer; Wilson 95% [0.2993, 0.7007], 10/20 wrong answers rejected; the sample was drawn on strict labels, so the classes are no longer balanced
- `judge_can_gate_lenient`: POST-HOC: the same 70 judged answers and verdicts as the test split above, calibration label from the lenient scorer; rule judge_tnr_below_floor: Wilson lower bound of TNR 0.2993 against the floor 0.6
- `claude_cli_calls_used`: ledger result lines; ceiling 900 for the module
- `bedrock_calls`: AWS credit $0.00 (Billing > Credits, 2026-11-29): no Bedrock call in this module

## Models

| Backend | Model | Version | Parameters |
|---|---|---|---|
| claude-cli | haiku | alias, resolved by the CLI on the run date; 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |
| llamacpp | Qwen3-8B-Q4_K_M.gguf | d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785 | {"chat_template_kwargs": {"enable_thinking": false}, "ctx": 8192, "max_tokens": 700, "seed": "run number 1..3", "temperature": 0.5} |
| claude-cli | sonnet | alias, resolved by the CLI on the run date; 2.1.332 (Claude Code) | {"json_schema": true, "strict_mcp_config": true, "tools": "none"} |

## Inputs

```json
{
  "bedrock": "not run: AWS credit $0.00",
  "bootstrap": {
    "resamples": 10000,
    "seed": 7
  },
  "judge_split": {
    "dev_intents": 20,
    "seed": 7
  },
  "kept": "nothing: llama-server stopped with make model-stop",
  "margin_pp": 2.0,
  "max_steps": 3,
  "questions": "evals/questions.yml: 66 intents, every phrasing (first phrasing only for the degraded-2 candidate; claude: every third intent, first phrasing, 22 items per run)",
  "scoring": "result sets by type against truth_sql, docs/eval-gate.md"
}
```

## Replicate

Seed: 7.

```sh
make warehouse-data-build
make eval-gate-model-start
make eval-gate-run
make model-stop
make eval-gate-ci
make eval-gate-card
```

## Preview or Beta features touched

none
