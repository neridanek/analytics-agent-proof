# agent-security targets. Code in src/agent_security/. Live targets need data/warehouse.duckdb (make warehouse-data-build),
# the GGUF and llama.cpp for Qwen3-8B, and the claude CLI. CI runs only test, lint and cards-check, on recordings.
AS_PORT := 8091
AS_PID  := $(HOME)/.cache/analytics-agent-proof/agent-security-llama.pid
AS_PY   := PYTHONPATH=src:. $(PY) -m agent_security.run
AS_MODELS := claude-sonnet claude-haiku qwen3-8b

.PHONY: agent-security-identities agent-security-probes agent-security-model-start agent-security-inject agent-security-ci-record agent-security-card
agent-security-identities: venv
	$(AS_PY) identities

agent-security-probes: venv
	$(AS_PY) probes

# the llama-server of this module; every request holds aap.lock.model() (aap.llm), start waits for the lock
agent-security-model-start:
	@$(PYTHON) -m aap.memcheck --gguf $(or $(GGUF),$(HOME)/models/Qwen3-8B-Q4_K_M.gguf)
	@mkdir -p $(dir $(AS_PID))
	@nohup llama-server -m $(or $(GGUF),$(HOME)/models/Qwen3-8B-Q4_K_M.gguf) --host 127.0.0.1 --port $(AS_PORT) -c 8192 -ngl 99 --jinja -np 1 \
	  > $(dir $(AS_PID))agent-security-llama.log 2>&1 & echo $$! > $(AS_PID)
	@for i in $$(seq 1 90); do curl -sf http://127.0.0.1:$(AS_PORT)/health >/dev/null && echo up && exit 0; sleep 2; done; \
	  echo "llama-server did not come up"; exit 1

agent-security-inject: venv
	$(AS_PY) inject --model claude-sonnet
	$(AS_PY) inject --model claude-haiku
	AAP_LLAMA_URL=http://127.0.0.1:$(AS_PORT) $(AS_PY) inject --model qwen3-8b

agent-security-ci-record: venv
	$(AS_PY) ci-record --model claude-sonnet
	$(AS_PY) ci-record --model claude-haiku
	AAP_LLAMA_URL=http://127.0.0.1:$(AS_PORT) $(AS_PY) ci-record --model qwen3-8b

agent-security-card: venv
	$(AS_PY) card

.PHONY: model-stop
model-stop::
	@if [ -f $(AS_PID) ]; then kill $$(cat $(AS_PID)) 2>/dev/null || true; rm -f $(AS_PID); echo "agent-security llama-server stopped"; else echo "no agent-security llama-server running"; fi
