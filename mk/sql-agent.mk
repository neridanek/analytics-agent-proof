# sql-agent targets. The agent code is in src/sql_agent/. Live targets need the GGUF (outside the repo) and
# llama.cpp; CI runs only `test`, `lint` and `cards-check` from the main Makefile, on recordings.
GGUF            ?= $(HOME)/models/Qwen3-8B-Q4_K_M.gguf
SQL_AGENT_PORT  ?= 8089
SQL_AGENT_PID   := $(HOME)/.cache/analytics-agent-proof/sql-agent-llama.pid
SQL_AGENT_PY    := PYTHONPATH=src $(PY) -m sql_agent.smoke

.PHONY: sql-agent-bench sql-agent-model-start sql-agent-smoke sql-agent-ci-record sql-agent-card sql-agent-help
sql-agent-help:
	@echo "sql-agent-bench, sql-agent-model-start, sql-agent-smoke, sql-agent-ci-record, sql-agent-card, model-stop"

sql-agent-bench: venv
	$(SQL_AGENT_PY) bench --gguf $(GGUF)

sql-agent-model-start:
	@$(PYTHON) -m aap.memcheck --gguf $(GGUF)
	@mkdir -p $(dir $(SQL_AGENT_PID))
	@nohup llama-server -m $(GGUF) --host 127.0.0.1 --port $(SQL_AGENT_PORT) -c 8192 -ngl 99 --jinja -np 1 \
	  > $(dir $(SQL_AGENT_PID))sql-agent-llama.log 2>&1 & echo $$! > $(SQL_AGENT_PID)
	@for i in $$(seq 1 90); do curl -sf http://127.0.0.1:$(SQL_AGENT_PORT)/health >/dev/null && echo up && exit 0; sleep 2; done; \
	  echo "llama-server did not come up"; exit 1

sql-agent-smoke: venv
	AAP_LLAMA_URL=http://127.0.0.1:$(SQL_AGENT_PORT) $(SQL_AGENT_PY) smoke --backend llamacpp
	$(SQL_AGENT_PY) smoke --backend claude-cli

sql-agent-ci-record: venv
	AAP_LLAMA_URL=http://127.0.0.1:$(SQL_AGENT_PORT) $(SQL_AGENT_PY) ci-record --backend llamacpp
	$(SQL_AGENT_PY) ci-record --backend claude-cli

sql-agent-card: venv
	$(SQL_AGENT_PY) card

# double-colon: other modules may add their own model-stop recipe without overriding this one
.PHONY: model-stop
model-stop::
	@if [ -f $(SQL_AGENT_PID) ]; then kill $$(cat $(SQL_AGENT_PID)) 2>/dev/null || true; rm -f $(SQL_AGENT_PID); echo "sql-agent llama-server stopped"; else echo "no sql-agent llama-server running"; fi
