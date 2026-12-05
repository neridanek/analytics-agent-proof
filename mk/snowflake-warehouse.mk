# snowflake-warehouse targets. Live targets need a Snowflake account (connections aap-admin, aap-agent, aap-agent-us in the
# Snowflake CLI config), `claude`, and for Qwen3-8B llama.cpp. CI runs only `snowflake-warehouse-ci` (replay, no account).
SW := PYTHONPATH=src:. $(PY) -W ignore -m snowflake_warehouse

.PHONY: snowflake-warehouse-help snowflake-warehouse-setup snowflake-warehouse-catalog snowflake-warehouse-recall snowflake-warehouse-truth \
        snowflake-warehouse-calibration snowflake-warehouse-threshold snowflake-warehouse-candidates \
        snowflake-warehouse-claude snowflake-warehouse-qwen snowflake-warehouse-security snowflake-warehouse-credits \
        snowflake-warehouse-card snowflake-warehouse-ci
snowflake-warehouse-help:
	@echo "order: setup, catalog, truth (commit), calibration, threshold (commit), candidates, claude, qwen, security, credits, card, ci"

snowflake-warehouse-setup: venv
	$(SW) setup --apply

snowflake-warehouse-catalog: venv
	$(SW) catalog

snowflake-warehouse-truth: venv
	$(SW) truth

snowflake-warehouse-calibration: venv
	AAP_LLM=claude-cli AAP_RECORD=1 $(SW) run haiku-ref-1 haiku-ref-2

snowflake-warehouse-threshold: venv
	$(SW) threshold

snowflake-warehouse-candidates: venv
	AAP_LLM=claude-cli AAP_RECORD=1 $(SW) run haiku-ref-3 haiku-degraded-1 haiku-degraded-2

snowflake-warehouse-claude: venv
	AAP_LLM=claude-cli AAP_RECORD=1 $(SW) run sonnet-ref-1 sonnet-ref-2 sonnet-ref-3

# llama-server on the port of eval-gate-model-start (make eval-gate-model-start), first phrasings only
snowflake-warehouse-qwen: venv
	AAP_LLM=llamacpp AAP_LLAMA_URL=http://127.0.0.1:$(EG_PORT) AAP_RECORD=1 $(SW) run --workers 1 qwen3-8b-1 qwen3-8b-2 qwen3-8b-3

snowflake-warehouse-security: venv
	$(SW) security
	AAP_LLM=claude-cli AAP_RECORD=1 $(SW) inject haiku sonnet

snowflake-warehouse-credits: venv
	$(SW) credits

snowflake-warehouse-card: venv
	$(SW) card

# the gate used by CI: replays the recordings of the candidates, exits 1 below the threshold or on a missing recording
snowflake-warehouse-ci: venv
	AAP_LLM=recorded $(SW) ci
snowflake-warehouse-recall: venv
	$(SW) recall

