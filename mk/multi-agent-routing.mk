# multi-agent-routing targets. Live targets need data/warehouse.duckdb (make warehouse-data-build) and the claude CLI;
# CI runs only test, lint and cards-check (main Makefile) on committed recordings. No Bedrock, no local model, no Docker.
MR := PYTHONPATH=src:. .venv/bin/python -m multi_agent_routing

.PHONY: multi-agent-routing-smoke multi-agent-routing-resolve multi-agent-routing-run multi-agent-routing-card
multi-agent-routing-smoke: venv warehouse-data-build
	AAP_LLM=claude-cli AAP_RECORD=1 $(MR) smoke

multi-agent-routing-resolve: venv
	$(MR) resolve

# order: pairs single-N, graph-N (see docs/multi-agent-routing.md)
multi-agent-routing-run: venv warehouse-data-build
	AAP_LLM=claude-cli AAP_RECORD=1 $(MR) run single-1 graph-1 single-2 graph-2 single-3 graph-3

multi-agent-routing-card: venv
	$(MR) card
