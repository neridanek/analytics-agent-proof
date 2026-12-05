# tracing-cost targets. The shared stub in this directory still names a phony target `tracing-cost`; these start
# with `tracing-cost-`. Stage A has no live target: export needs keychain keys (service aap-langfuse).
SPANS ?= results/tracing-cost/spans.jsonl
.PHONY: tracing-cost-table tracing-cost-export
tracing-cost-table: venv
	PYTHONPATH=src $(PY) -m tracing_cost table $(SPANS)
tracing-cost-export: venv
	PYTHONPATH=src $(PY) -m tracing_cost export $(SPANS)
.PHONY: tracing-cost-run tracing-cost-card
tracing-cost-run: venv
	PYTHONPATH=src $(PY) -m tracing_cost run
tracing-cost-card: venv
	PYTHONPATH=src $(PY) -m tracing_cost card
